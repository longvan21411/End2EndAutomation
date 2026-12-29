import { useState } from "react";
import { errorText, locationOf, type Api, type DocumentRow } from "./api";

export function DocumentInfo({ doc, api }: { doc: DocumentRow; api: Api }) {
    const [preview, setPreview] = useState(doc.preview);
    const [error, setError] = useState("");
    const [loading, setLoading] = useState(false);
    async function load() {
        if (preview || loading) return;
        setLoading(true);
        setError("");
        try {
            const detail = await api.request<DocumentRow>(
                "/documents/" + doc.document_id,
            );
            if (detail.revision !== doc.revision)
                throw Error("Source changed. Refresh before reviewing.");
            setPreview(detail.preview ?? []);
        } catch (e) {
            setError(errorText(e));
        } finally {
            setLoading(false);
        }
    }
    return (
        <details
            className="source-preview"
            onToggle={(e) => {
                if (e.currentTarget.open) void load();
            }}
        >
            <summary>
                Preview · {doc.status} · {doc.chunk_count} chunks ·{" "}
                {doc.embedding_tokens?.toLocaleString() ?? "Unknown"} embedding
                tokens
            </summary>
            {loading && <p role="status">Loading preview…</p>}
            {error && <p role="alert">{error}</p>}
            {preview?.length === 0 && <p>No preview available.</p>}
            {preview?.map((chunk) => (
                <blockquote key={chunk.ordinal}>
                    <small>
                        {locationOf({ source: doc.source, ...chunk.locator })}
                    </small>
                    <br />
                    {chunk.excerpt}
                </blockquote>
            ))}
        </details>
    );
}
