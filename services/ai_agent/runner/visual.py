"""Visual comparisons only on live authorized and compatible redacted captures."""

import base64
from io import BytesIO
from typing import Literal
from uuid import UUID

import numpy as np
from PIL import Image
from pydantic import Field, model_validator

from ..git.providers import Unavailable
from . import broker, browser, inspection, media

SKILL = "ui_visual_regression"
METHOD = {
    "version": 1,
    "pixel_channel_delta": 8,
    "luma_block_size": 8,
    "luma_delta": 4,
    "max_changed_pixels": 12,
    "max_mask_fraction": 0.25,
}


class Conflict(Exception):
    pass


class Request(browser.Strict):
    action: Literal["compare", "approve", "rollback", "history"]
    handle: UUID
    digest: media.Digest
    expected_version: int | None = Field(default=None, ge=0, strict=True)
    restore_version: int | None = Field(default=None, ge=1, strict=True)
    overlay: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_operation(self):
        if (
            (self.action in ("approve", "rollback")) != (self.expected_version is not None)
            or (self.action == "rollback") != (self.restore_version is not None)
            or self.overlay
            and self.action != "compare"
        ):
            raise ValueError
        return self


def environment(meta, engine, runner):
    if (
        not meta.get("locale")
        or meta.get("custom_fonts") != 0
        or not meta.get("ready")
        or meta.get("masks") is None
        or meta.get("mask") != "reviewed-v1"
    ):
        return None
    w, h = meta["viewport"]
    if (
        any(a <= 0 or b <= 0 for _, _, a, b in meta["masks"])
        or sum(a * b for _, _, a, b in meta["masks"]) > w * h * METHOD["max_mask_fraction"]
    ):
        return None
    return broker.digest(
        [
            "capture-v1",
            "send-focus",
            "Chromium",
            engine,
            runner,
            meta["locale"],
            meta["theme"],
            meta["viewport"],
            meta["scale"],
            meta["mask"],
            meta["masks"],
            METHOD,
        ]
    )


def diff(before, after, overlay=False):
    def array(data):
        with Image.open(BytesIO(data)) as image:
            return np.asarray(image.convert("RGB"), dtype=np.int16)

    a, b = array(before), array(after)
    if a.shape != b.shape:
        return {"result": "uncomparable"}
    h, w, _ = a.shape
    delta = b - a
    changed = np.max(np.abs(delta), axis=2) > METHOD["pixel_channel_delta"]
    count = int(changed.sum())
    # Compare mean perceived luminance per 8x8 block to reject low-level channel noise.
    y = delta @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    size = METHOD["luma_block_size"]
    blocks = (
        np.abs(y.reshape(h // size, size, w // size, size).mean(axis=(1, 3))) > METHOD["luma_delta"]
    )
    regions = []
    for top in range(0, h, 128):
        for left in range(0, w, 128):
            ys, xs = np.where(changed[top : top + 128, left : left + 128])
            if len(xs):
                regions.append(
                    [
                        float((left + xs.min()) / w),
                        float((top + ys.min()) / h),
                        float((left + xs.max() + 1) / w),
                        float((top + ys.max() + 1) / h),
                    ]
                )
    result = {
        "result": "changed" if count > METHOD["max_changed_pixels"] or blocks.any() else "stable",
        "changed_pixels": count,
        "fraction": count / (w * h),
        "luma_blocks": int(blocks.sum()),
        "regions": regions,
        "description": f"{count} pixels in {len(regions)} regions above tolerance.",
    }
    if overlay:
        layer = np.zeros((h, w, 4), dtype=np.uint8)
        layer[changed] = [232, 30, 80, 190]
        result["overlay_png"] = base64.b64encode(media.encode(Image.fromarray(layer))).decode()
    return result


def read(db, owner, agent, handle):
    return db.execute(
        """SELECT j.*,s.handle,s.metadata,s.digest,s.policy,s.profile_id,s.ciphertext
        FROM ai_ui_screenshots s JOIN ai_agent_jobs j USING(run_id)
        WHERE j.owner_id=%s AND j.project=%s AND j.skill=%s AND s.handle=%s
        AND j.status IN ('passed','failed') AND j.expires_at>now() AND s.kind='capture'
        FOR SHARE OF j,s""",
        (owner, agent.id, inspection.SKILL, handle),
    ).fetchone()


def pixels(db, owner, subject, agent, config, row, snapshot):
    # Historical baselines can outlive a branch advance. Require the same current Git
    # scope and an explicit deployment and media grant for the original build.
    if not row or (row["repository_id"], row["scope_hash"], row["configuration_version"]) != (
        snapshot.rid,
        snapshot.scope,
        agent.configuration_version,
    ):
        raise Unavailable
    artifact = row["artifact"]
    if (
        broker.digest(artifact) != row["artifact_digest"]
        or artifact.get("scenario") != "capture-v1"
        or artifact.get("screenshot") != str(row["handle"])
        or artifact.get("profile_id") != row["profile_id"]
    ):
        raise Unavailable
    target = inspection.authorized_target(
        subject,
        agent,
        inspection.Submit(
            repo=snapshot.rid,
            revision=row["sha"],
            operation_id=row["operation_id"],
            scenario="capture-v1",
        ),
        config,
    )
    if target.app != artifact["build"]:
        raise Unavailable
    policy, _ = media.authorize(config, target, subject, agent)
    if (
        not policy.download
        or broker.digest(policy.model_dump(mode="json")) != artifact["media_policy"]
    ):
        raise Unavailable
    data = media.access(
        db,
        owner,
        subject,
        agent,
        config,
        row,
        target,
        media.Request(action="download", handle=row["handle"]),
        None,
    )
    return environment(row["metadata"], artifact["browser"], target.runner), data


def run(db, owner, subject, agent, config, request, can_approve):
    if not agent.can("ui_ux", SKILL) or (
        request.action in ("approve", "rollback") and not can_approve
    ):
        raise Unavailable
    with db.transaction():
        candidate = read(db, owner, agent, request.handle)
        if not candidate or candidate["digest"] != request.digest:
            raise Unavailable
        snapshot, _ = inspection.recheck(db, candidate, subject, agent, config)
        env, after = pixels(db, owner, subject, agent, config, candidate, snapshot)
        if not env:
            return {"result": "uncomparable", "reason": "unverified_environment_or_mask"}
        key = (owner, agent.id, snapshot.rid, env)
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (env,))

        def history(version=None):
            return db.execute(
                """SELECT * FROM ai_ui_visual_baselines WHERE owner_id=%s
                AND project=%s AND repository_id=%s AND environment=%s
                AND (%s::integer IS NULL OR version=%s)
                ORDER BY version DESC LIMIT 50""",
                (*key, version, version),
            ).fetchall()

        records = history()
        version = records[0]["version"] if records else 0
        result = {
            "environment": env,
            "version": version,
            "method": METHOD,
            "candidate": candidate["digest"],
            "revision": candidate["sha"],
        }
        if request.action == "history":
            result["history"] = [
                {k: r[k] for k in ("version", "decision", "reviewer", "created_at")}
                for r in records
            ]
            return result
        if request.expected_version is not None and request.expected_version != version:
            raise Conflict
        selected = candidate
        if request.action == "rollback":
            previous = history(request.restore_version)
            if not previous or request.restore_version >= version:
                raise Conflict
            selected = read(db, owner, agent, previous[0]["handle"])
            if (
                not selected
                or selected["digest"] != previous[0]["digest"]
                or pixels(db, owner, subject, agent, config, selected, snapshot)[0] != env
            ):
                raise Unavailable
        elif records:
            base = read(db, owner, agent, records[0]["handle"])
            if not base:
                if request.action == "compare":
                    return dict(result, result="uncomparable", reason="baseline_expired")
            else:
                old_env, before = pixels(db, owner, subject, agent, config, base, snapshot)
                if old_env != env or base["digest"] != records[0]["digest"]:
                    return dict(result, result="uncomparable", reason="incompatible_baseline")
                result.update(
                    baseline=base["digest"],
                    baseline_revision=base["sha"],
                    **diff(before, after, request.overlay),
                )
                if request.action == "approve" and result["result"] != "stable":
                    raise Conflict
        snapshot.check()
        if request.action == "compare":
            result.setdefault("result", "uncomparable")
            return result
        if selected["status"] != "passed":
            raise Conflict
        db.execute(
            """INSERT INTO ai_ui_visual_baselines
            (owner_id,project,repository_id,environment,version,handle,digest,revision,decision,reviewer)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                *key,
                version + 1,
                selected["handle"],
                selected["digest"],
                selected["sha"],
                request.action,
                subject,
            ),
        )
        return dict(result, version=version + 1, result=request.action, active=selected["digest"])
