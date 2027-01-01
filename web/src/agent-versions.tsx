import { useEffect, useState } from "react";
import { History } from "lucide-react";
import { errorText, type Api } from "./api";
import type { Profile } from "./agents";

type Revision = {
    revision: number;
    version: string;
    operation: "create" | "edit" | "restore" | "baseline" | "default";
    enabled: boolean;
    editor: string | null;
    changed_at: string | null;
    restored_from: number | null;
};
type Snapshot = { profile: Profile; enabled: boolean };
type Props = {
    api: Api;
    current: Snapshot;
    revision: number;
    restored: (revision: number, source: number) => Promise<void>;
};
const access = (profile: Profile) =>
    profile.subjects?.join(", ") ?? "All signed-in accounts";
const state = (enabled: boolean) => (enabled ? "Enabled" : "Disabled");
const operations = {
    create: "Created",
    edit: "Edited",
    restore: "Restored",
    baseline: "Existing configuration",
    default: "Built-in default",
};

function fields({ profile, enabled }: Snapshot): Record<string, string> {
    return {
        "Chat access": state(enabled),
        "Allowed accounts": access(profile),
        "Display name": profile.name,
        Instructions: profile.instructions,
        "Document IDs": profile.documents.join("\n") || "None",
        "Maximum attempts": String(profile.max_attempts),
        "Model timeout": profile.model_timeout_seconds + " s",
        ...Object.fromEntries(
            Object.entries(profile.skills).map(([role, skills]) => [
                "Skills · " + role,
                skills.join(", "),
            ]),
        ),
    };
}

function Comparison({
    api,
    current,
    revision,
    restored,
    selected,
}: Props & { selected: Revision }) {
    const [snapshot, setSnapshot] = useState<Snapshot>();
    const [error, setError] = useState("");
    const [confirm, setConfirm] = useState(false);
    const [busy, setBusy] = useState(false);
    const [showAll, setShowAll] = useState(false);
    const base = "/agents/" + current.profile.id;
    const target = selected.revision;
    useEffect(() => {
        let active = true;
        api.request<Snapshot>(base + "/versions/" + target)
            .then((s) => {
                if (active) setSnapshot(s);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [api, base, target]);
    async function restore() {
        if (busy) return;
        setBusy(true);
        setError("");
        try {
            const result = await api.request<{ revision: number }>(
                base + "/restore",
                "POST",
                { target, revision },
            );
            await restored(result.revision, target);
        } catch (e) {
            setError(errorText(e));
            setBusy(false);
            setConfirm(false);
        }
    }
    if (!snapshot)
        return error ? (
            <p role="alert">{error}</p>
        ) : (
            <p role="status">Loading comparison…</p>
        );
    const left = fields(current),
        right = fields(snapshot);
    const keys = [...new Set([...Object.keys(left), ...Object.keys(right)])];
    const changes = keys.filter((key) => left[key] !== right[key]);
    return (
        <section aria-label="Revision comparison">
            <h3>
                Compare revision {revision} with revision {target}
            </h3>
            <div className="split">
                <span>{changes.length} changed fields</span>
                {!!changes.length && (
                    <label>
                        <input
                            type="checkbox"
                            checked={showAll}
                            onChange={(e) => setShowAll(e.target.checked)}
                        />{" "}
                        Include unchanged fields
                    </label>
                )}
            </div>
            <div className="revision-diff">
                <div>
                    <strong>Field</strong>
                    <strong>Current · {revision}</strong>
                    <strong>Selected · {target}</strong>
                </div>
                {(showAll || !changes.length ? keys : changes).map((key) => (
                    <div
                        key={key}
                        className={changes.includes(key) ? "changed" : ""}
                    >
                        <b>{key}</b>
                        <span>{left[key] ?? "Off"}</span>
                        <span>{right[key] ?? "Off"}</span>
                    </div>
                ))}
            </div>
            {!changes.length ? (
                <p>
                    The saved settings match. System Agent code is managed
                    separately.
                </p>
            ) : confirm ? (
                <div className="restore-confirm">
                    <strong>
                        Restore revision {target} as revision {revision + 1}?
                    </strong>
                    <p>
                        Chat will be {state(snapshot.enabled).toLowerCase()}.
                        Allowed accounts · {access(snapshot.profile)}
                    </p>
                    <p>
                        This applies the selected settings immediately using the
                        current System Agent code. Existing messages stay saved.
                        Chats bound to a different configuration become
                        read-only.
                    </p>
                    <div className="agent-actions">
                        <button
                            className="primary"
                            disabled={busy}
                            onClick={restore}
                        >
                            {busy ? "Restoring…" : "Confirm restore"}
                        </button>
                        <button
                            className="outline"
                            disabled={busy}
                            onClick={() => setConfirm(false)}
                        >
                            Cancel restore
                        </button>
                    </div>
                </div>
            ) : (
                <button className="outline" onClick={() => setConfirm(true)}>
                    Restore revision {target}
                </button>
            )}
            {error && <p role="alert">{error}</p>}
        </section>
    );
}

function HistoryList(props: Props) {
    const { api, revision, current } = props;
    const [rows, setRows] = useState<Revision[]>();
    const [selected, setSelected] = useState<number>();
    const [error, setError] = useState("");
    const id = current.profile.id;
    useEffect(() => {
        let active = true;
        api.list<Revision>("/agents/" + id + "/versions")
            .then((items) => {
                if (!active) return;
                if ((items[0]?.revision ?? 0) !== revision)
                    throw Error(
                        "The agent changed. Refresh Agent Management before comparing.",
                    );
                setRows(items);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [api, id, revision]);
    if (error) return <p role="alert">{error}</p>;
    if (!rows) return <p role="status">Loading version history…</p>;
    if (!rows.length)
        return (
            <p>
                This built-in profile has no saved edits. The first edit will
                preserve the default as revision 0.
            </p>
        );
    const entry = rows.find((r) => r.revision === selected);
    return (
        <>
            <div className="revision-list">
                {rows.map((row) => (
                    <button
                        key={row.revision}
                        className="agent-record-row"
                        aria-pressed={selected === row.revision}
                        disabled={row.revision === revision}
                        onClick={() => setSelected(row.revision)}
                    >
                        <span>
                            <strong>Revision {row.revision}</strong> ·{" "}
                            {operations[row.operation]}
                            {row.restored_from !== null &&
                                " from " + row.restored_from}{" "}
                            · {state(row.enabled)}
                            <small>
                                {row.editor && row.editor + " · "}
                                {row.changed_at &&
                                    new Date(row.changed_at).toLocaleString() +
                                        " · "}
                                {row.version.slice(0, 8)}
                            </small>
                        </span>
                        {row.revision === revision
                            ? "Current"
                            : selected === row.revision
                              ? "Selected"
                              : "Compare"}
                    </button>
                ))}
            </div>
            {rows.length === 1 && (
                <p>No earlier saved revisions are available.</p>
            )}
            {entry && (
                <Comparison {...props} selected={entry} key={entry.revision} />
            )}
        </>
    );
}

export function AgentVersions(props: Props) {
    const [expanded, setExpanded] = useState(false);
    return (
        <section className="agent-versions">
            <button
                className="outline"
                aria-expanded={expanded}
                onClick={() => setExpanded(!expanded)}
            >
                <History size={16} />
                Version history
            </button>
            {expanded && <HistoryList {...props} />}
        </section>
    );
}
