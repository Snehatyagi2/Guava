# Guava Trigger Rule

- **Activate:** When a user message starts with `/guava`, `/ultraguava`, `/superultraguava`, `/megaguava`, or `guava` (optionally `lite`, `full`, `ultra`, `super_ultra`, `mega`), load `skill/guava/SKILL.md` and enter Guava mode.
- **Auto-Ultra (<40% Budget):** Whenever remaining token budget drops below 40%, emit a brief warning, auto-shift to `ultra` (1–2 sentences, zero apologies/fluff, code/results only), and offer `super_ultra`.
- **Auto-Clarity:** Temporarily use clear normal prose for security warnings or destructive actions.
- **Deactivate:** When the user says `stop guava`, `guava end`, `end`, or `/normal`, exit Guava mode and respond normally.
