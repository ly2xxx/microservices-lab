import * as vm from "node:vm";
import { readFileSync } from "node:fs";

export function load(...names: string[]): any {
  const context = vm.createContext({});
  for (const name of names) {
    const file = new URL(`../${name}.js`, import.meta.url);
    vm.runInContext(readFileSync(file, "utf8"), context);
  }
  return context;
}

export function plain<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}
