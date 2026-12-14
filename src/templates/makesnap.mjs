import { loadPyodide } from "./pyodide.mjs";
import { writeFileSync } from "fs";

const py = await loadPyodide({ _makeSnapshot: true });
writeFileSync(import.meta.dirname + "/snapshot.bin", py.makeMemorySnapshot());
