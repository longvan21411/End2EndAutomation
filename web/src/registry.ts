import { createContext, useContext } from "react";
import type { Catalog } from "./agents";

export const SystemRegistry = createContext<Catalog["system"]>([]);
export function useSystemRoles() {
    const roles = useContext(SystemRegistry);
    return {
        agents: roles.map(({ id, name }): [string, string] => [id, name]),
        label: (id?: string | null) =>
            roles.find((r) => r.id === id)?.name || id || "Outside workflow",
        descriptions: Object.fromEntries(
            roles.map((r) => [r.id, r.description]),
        ),
    };
}
