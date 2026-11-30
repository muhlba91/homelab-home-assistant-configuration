import { readFileSync } from "node:fs";

// all_clear is added by boot.registry_config from backend.CLEAR_TEXT, a Python test keeps the two equal
export const WORDS = { ...JSON.parse(readFileSync(new URL("../words.json", import.meta.url), "utf8")), all_clear: "All clear" };
