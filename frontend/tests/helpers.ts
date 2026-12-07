import { TEMPLATES } from "../src/lib/templates.ts";
export const invoice = () => structuredClone(TEMPLATES.find((t) => t.key === "invoice_review")!.definition);
