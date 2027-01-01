# Inspect a React render path

## Run an analysis

1. In **Agent Management → User Agents**, select an authorized project. Grant the desired skill below plus Git tree and file reads. Connect an approved repository with source access for the individual subject. See [snapshot setup](PROJECT_PROFILES.md#setup).
2. Use the authenticated project repository list to obtain a repository UUID. Send JSON to `POST /api/ai-agent/agents/{id}/react-node/{skill}`. Replace the project ID, skill and placeholder values. The branch defaults to the configured branch. Omit the revision on the first request and pin the returned SHA for follow-up requests.
3. Open `profile.files[path].components` in the response. Each entry contains the component name, span, observations and findings. Inspect `partial` and `profile.limitations` before drawing conclusions. On HTTP 409 refresh the branch tip and repeat the related analyses at the new revision.

```json
{
  "repo": "<authorized repository UUID>",
  "ref": "main",
  "revision": "<40-character commit SHA>"
}
```

| Skill | Evidence |
|---|---|
| `react_component_analysis` | Function components, parameter names, JSX children and props, candidate local and relative component links, unresolved and lazy children |
| `react_hooks_review` | Hook calls, dependency names, cleanup candidates, possible stale captures and update loops, unknown custom hooks |
| `react_state_analysis` | Context, reducer, state and store bindings, controlled inputs, awaits, setter transitions and candidate request races |
| `react_render_debug` | Keyboard, click and form event bindings, local handler chains, state writes and property reads that may fail after a null update |
| `react_ui_review` | Native semantics, keyboard activation, image alternatives, feedback announcements, unstable keys and inline visibility |
| `react_error_handling` | Possible async rejection gaps, null render risks and unverified parent error boundaries |

Each grant enables one report. The API checks Git policy and project access even for cached results. These operations use no model or embedding calls. Existing Chat review and profile grants are unchanged.

## Read a finding

Match the repository, revision and path before joining observations. Line ranges start at 1. Byte offsets start at 0 and exclude the ending byte. Findings include a severity, confidence, reason and proposed regression scenario. `possible` describes a static candidate. `unknown` means additional evidence is needed. No operation runs application code. The result always carries `mode: "static"` and `browser_reproduced: false`.

### Labeled submission fixture

The [test fixture](../../../tests/test_ai_web_profile.py) defines a small Chat component in memory. Its expected paths are pinned by assertions on both line ranges and byte slices.

| Trigger | Event line | Handler | State change | Render |
|---|---|---|---|---|
| Enter | 11, onKeyDown | send, lines 4–9 | line 6, setRows(null) | line 13, rows.map |
| Click | 12, onClick | send, lines 4–9 | line 6, setRows(null) | line 13, rows.map |

Line 5 turns on loading. Line 6 clears the array before the awaited update on line 7. If React renders during the wait, reading `map` on null can throw. Line 8 clears loading only after a successful request. The fixture also lacks local rejection handling and allows overlapping submissions. These are synthetic examples for testing the analyzer.

| Candidate | Severity | Suggested regression |
|---|---|---|
| Null render | High | Delay the reply and submit with Enter and click. Keep the view mounted with loading feedback until rows arrive. |
| Missing recovery | High | Reject the request. Check an accessible error, cleared loading state and working retry. |
| Overlapping replies | Medium | Resolve two requests in reverse order. Verify the newest result remains visible. |
| Unverified boundary | Medium | Force a child render failure and check the parent fallback and retry behavior. |

The healthy fixture uses a stable ref and setter in a mount-only effect, a separate subscription with cleanup and a declared input dependency, a stable key and accessible status. Those patterns should produce no findings. Additional fixtures cover aliased imports, unknown hooks, deferred children, missing dependencies, form submission, optional chaining, error transitions and visibility.

## Limits

The [analyzer](../../../services/ai_agent/agents/react_analysis.py) uses the [Phase 05 parser and snapshot limits](PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision). It analyzes named functions and function variables, up to 64 per file, with up to 512 calls, tags or named handlers per component. A render trace visits up to 16 handlers per event and returns up to 128 paths per component. It does not infer all class components, higher-order wrappers, complex guards, runtime promise ordering, store implementations or ancestor boundaries. A default import with one visible component is only a candidate. Inline CSS checks cannot determine computed styles, responsive layout or actual screen reader behavior. Inspect uncertain findings before changing application code.
