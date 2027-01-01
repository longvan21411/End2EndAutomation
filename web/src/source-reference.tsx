import { locationOf, type Citation } from "./api";

export function SourceReference({ citation: c }: { citation: Citation }) {
    const label = locationOf(c);
    if (
        !c.managed_url ||
        !/^https:\/\/(?:[a-z0-9-]+\.)+[a-z]{2,63}\/[a-zA-Z0-9._~/-]*$/.test(
            c.source,
        )
    )
        return <>{label}</>;
    return (
        <span style={{ overflowWrap: "anywhere" }}>
            <a href={c.source} target="_blank" rel="noopener noreferrer">
                {label}
            </a>
            {" · revision "}
            {c.revision} · chunk {c.chunk_id}
        </span>
    );
}
