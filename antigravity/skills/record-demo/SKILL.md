---
name: record-demo
description: >-
  Record a short demo video of a feature in a running web app using the bundled Playwright
  and ffmpeg harness, with a visible pointer, click highlights, captions, an .srt file, and an mp4.
---

# /record-demo — Feature Demo Recorder

Records a web feature in motion for stakeholders: a visible pointer that glides to each
control, click highlights, captions, title cards, a time-bounded `.srt`, and an `.mp4`.

Resolve `<skill_dir>` as the directory containing this `SKILL.md` file
(e.g. `<plugin_root>/skills/record-demo`). Never write videos, drivers, or scratch files
inside the target repository — always write them to a temporary or caller-supplied directory.

## Step 1: Dependency check

```bash
node "<skill_dir>/deps.js" check --project <target project dir>
```

Add `--mode screen` when the flow spans multiple tabs or windows (Linux only).
The command prints JSON with `ok`, `mode`, `missing`, and `items`. When `ok` is `false`,
install nothing automatically:
- Inside a workflow run: stop and return `status: "skipped"` with `missing`.
- In an interactive session: show each missing item and its `install` hint, then wait for user direction.

## Step 2: Write the driver outside the repository

Write a temporary Node script (using the literal absolute `<skill_dir>` path):

```js
const { recordDemo } = require('<skill_dir>/record-harness.js');

recordDemo({
  outName: 'feature-demo',
  outDir: process.env.DEMO_OUT_DIR,
  projectDir: process.cwd(),
  brand: 'App · Feature',
  baseUrl: 'http://localhost:3000/',
  viewport: { width: 1280, height: 720 },
  scenes: [
    async (c) => {
      await c.page.goto(c.baseUrl);
      await c.titleCard('Feature Name', 'Short subtitle');
      await c.sleep(2500);
      await c.dropTitleCard();
    },
    async (c) => {
      await c.caption('1', 'Open the form');
      await c.click('#open-form');
      await c.sleep(1000);
    },
  ],
});
```

## Step 3: Run and verify

Run from the target project directory, passing any credentials via environment variables only:

```bash
DEMO_OUT_DIR=<output dir> node <driver path>
```

Read `VIDEO_MP4=<path>` and `VIDEO_SRT=<path>` from stdout, then inspect key frames with:

```bash
bash "<skill_dir>/contact-sheet.sh" <video.mp4> <out.png> 3 <t1> <t2> <t3>
```

## Key `ctx` helpers & gotchas

- Helpers: `c.goto(url)`, `c.sleep(ms)`, `c.titleCard(big, small?)`, `c.dropTitleCard()`,
  `c.caption(step, title, sub?)`, `c.click(target, opts?)`, `c.type(target, text)`,
  `c.press(key, label?)`, `c.choose(target, value)` (for native `<select>`), `c.mark(target)`, `c.unmark()`.
- Caption bars render inside page DOM, so prefer `id`, role, or test-id selectors over `:has-text(...)`.
- Never tint backgrounds to highlight elements; use `c.mark(target)`.
