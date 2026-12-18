# Visual element catalog (Apps, Getting Started and AI; checked against main 2026-11-30)

Paths are in keboola/connection-docs; every component below is on main. Line numbers are main's on
2026-11-30. Every element must survive the markdown twin: plain-string props on one line, one `<li>`
per line.

## Prereqs: the "Before you start" box

- **Where:** one component, `src/components/Prereqs.astro`; the wording of every shared item lives in
  `src/components/prereqs.mjs`, which the markdown twin reads too. Styles `.prereqs`, `.fromto`,
  `.prereqs__tab` in `custom.css`. There is no separate Getting Started copy.
- **On every how-to, tutorial and connector page** (D17), right after the lede and the type marker,
  instead of a "Before you start" or "Prerequisites" heading with a list. The page is `.mdx` for it. 19 pages on main:
  `getting-started/` 13, `data-apps/` 5, `ai/docs-for-agents.mdx`.
- **Props** (keep the opening tag on one line, the twin reads it line by line):
  - `needs`: shared "You need" items in order, from `prereqs.mjs`: `'project'` (links to Create or join
    a project), `'projectWithKai'` (a project on a stack with Kai; use it instead of `project`),
    `'google'`, `'kai'`. Default `['project']`; `needs={[]}` for a page that needs only its own items.
  - `tabs`: `3` (Prompt, UI, CLI / API), `2` (Prompt, UI) or `0` (default). Adds "What each tab needs"
    with the default lines from `prereqs.mjs`. It takes the first N tabs, so a page with only UI and
    CLI tabs writes the CLI line as an item: `<li><strong>For the CLI / API tab:</strong> …</li>`.
  - `id`: `id="before-you-start"`, the anchor links point at (D17); leave it out only on a page with
    several boxes.
  - `groupLabel`: the label of a second list for a page with two ways through; its items are
    `<li slot="group">`.
- **Children:** page items as `<li>` (one per line, `<strong>` on the thing, then where to get it);
  `<span slot="from">` / `<span slot="to">` for the "Where you are" → "When you finish" cards on a step
  page; `<span slot="prompt|ui|cli">` to replace one tab's default line.
- **Examples:** `getting-started/load/index.mdx:25` (`needs`, `tabs={3}`, from/to),
  `getting-started/write/index.mdx:22` (`needs={['project', 'google']} tabs={2}`),
  `data-apps/build-locally.mdx:26` (`id`, `groupLabel`), `data-apps/getting-started.mdx:17`
  (`projectWithKai`, `kai`), `ai/docs-for-agents.mdx:14` (`needs={[]}`, own items only).

## FromTo: where you are, when you finish

- **Where:** `src/components/getting-started/FromTo.astro`. `<FromTo from="nothing exists yet." to="a project you can sign in to." />`
- **Use** on a hub or a standalone page; step pages put the same two cards inside `<Prereqs>`
  through its `from`/`to` slots.
- **Example:** `getting-started/index.mdx:43`.

## PathIntro + Tabs: Prompt, UI, CLI / API

- **Where:** `src/components/getting-started/PathIntro.astro` + Starlight `<Tabs syncKey="howto">`, under `## Set it up`.
- **Labels are a contract**, byte for byte: `Prompt`, `UI`, `CLI / API`. The sync key remembers the
  reader's choice by label text; a different spelling silently drops out of the sync.
- **Use:** `<PathIntro tabs={3} manual={false} approvals={false} yours="…" />` once, before the first tabs.
- **Example:** `getting-started/app/index.mdx:71` (PathIntro) and `:97` (tabs). 9 pages use
  `syncKey="howto"` with these labels. The Apps pages sync their own choices instead: `syncKey="ai-client"` (Claude Code, Cursor, …), `"oidc-provider"`,
  `"os"`. A new task page with Prompt / UI / CLI ways through uses `howto` and these labels.

## FlowStrip: how it works in three or four boxes

- **Where:** `src/components/getting-started/FlowStrip.astro`, styles `.gs-flow`.
- **Use:** `<FlowStrip steps="A URL|The HTTP connector, one row per file|A table in Storage" label="…" />`;
  `code` in backticks renders as code; the twin prints the steps joined with arrows.
- **Example:** `getting-started/app/index.mdx:90`. Replaces "three paragraphs about the mechanism".

## StageStrip: numbered dots for 3 to 6 stages

- **Where:** `src/components/StageStrip.astro` (main), styles `.stage-strip`. Full procedure: `docs-stage-strip`.
- **Use:** `<StageStrip label="Building with an AI agent, in four stages" caption="…">` with one
  `<li><strong><a href="#anchor">Title</a></strong> 12 words or fewer.</li>` per stage, each on one line.
- **Example:** `data-apps/build-locally.mdx:65`. At most two strips per page.

## CourseLine and PageMeta: the course frame (Getting Started only)

- `<PageMeta genre="Tutorial" />` under the title: the page type for a cold landing (G1). `time="…"` only
  on the hub; `guide="Going further"` on a side trip off the course (`load/database.mdx`, `write/`).
- `<CourseLine current="load" />` at the top of a step (dots, done steps filled, this one ringed);
  `<CourseLine layout="list" />` on the hub. The course lives in `course.mjs`.
- Pages with the course bar are exempt from the `Next` footer (D5) and end with `## Going further`.

## The end of a task page

- `## Check it worked` (or `## Run it and check the result`): a value, a row count, a screen, quoted
  command output. Then `## If it goes wrong`: a list of `**The symptom.** The one fix.` Examples:
  `getting-started/load/database.mdx:208` and `:223`.

## Check tabs: the reader checks without clicking (D18)

- **Use** on every `**Check:**` (or Check it worked) whose answer lives in Keboola: a bucket, table, row
  count, primary key, column types, a file and its tags, a job's status, a configuration, flow, schedule,
  workspace, data app or stream. Not for warehouse SQL, a vendor's UI, a local file or terminal output.
- **Markup** (blank lines as shown; labels and `syncKey` are the Getting Started contract):

  ````mdx
  **Check:**

  <Tabs syncKey="howto">
  <TabItem label="Prompt">

  ```text title="Prompt" wrap
  Did the latest job of my HTTP data source configuration succeed, and which tables did it load, with row counts?
  ```

  Kai only reads here, so it asks for no approval, and its answer links to what it found in your project.

  </TabItem>
  <TabItem label="UI">

  The job ends with **Success**, and the tables are in the bucket `in.c-…`.

  </TabItem>
  <TabItem label="CLI / API">

  ```bash
  kbagent job list --component-id keboola.ex-http --limit 1
  ```

  The job's `status` shows `success`.

  </TabItem>
  </Tabs>
  ````

- **Prompt:** a question only; never ask Kai to change, run or delete. Kai answers with links into the
  reader's own project, which is the deep link a static URL can't give.
- **CLI / API:** read-only kbagent commands only, syntax exactly as in `_data/cli/command-reference.md`,
  and name the output field (`status`, `rows_count`, `primary_key`, `tags`, `state`). Component IDs come
  from the Developer Portal, never a guess. No command fits: drop this TabItem, keep Prompt and UI.
- **The box:** `tabs={3}` on `<Prereqs>`, plus
  `<span slot="cli"><a href="/cli/getting-started/">kbagent</a>, connected to your project. The checks only read.</span>`.
- **Examples:** `storage/buckets/index.mdx`, `components/extractors/storage/aws-s3/index.mdx`
  (connection-docs #1285, #1289).

## SampleData: the sample tables as cards

- **Where:** `getting-started/SampleData.astro`, data in `sample.mjs` (the twin reads it too).
- **Use:** `<SampleData />`. Replaced a paragraph plus a three-column table (David Esner, 2026-09-29: "too much text").

## CardGrid + LinkCard: where to go next

- **Where:** Starlight built-ins. `<CardGrid><LinkCard title="kbagent CLI" href="/cli/getting-started/" description="…" /></CardGrid>`
- **Use** for a choice between destinations (hub endings, "other ways to do this"); not for a reading order (that is `Next`).
- **Example:** `getting-started/index.mdx:144`.

## Collapsibles

- `<details><summary>What the forecast URL asks for</summary> … </details>`: detail most readers skip
  (the full URL, an error table, a "why" aside). 46 of them across Getting Started; the summary is a
  question or a noun phrase the skimmer can judge.

## Asides

- `:::tip[Find the exact names in Storage]`, `:::note[Your bucket name will differ]`, `:::caution`.
  The title states the point; the body is two or three lines.

## Diagrams

- Hand-authored SVG under `public/<section>/`, referenced as an image with alt text that says what
  the picture says: `public/cli/how-it-works.svg`, `public/workspace/workspace-states.svg`.
  Keboola palette (`docs-clip/references/explainer-look.md`), text as text (not outlined).
- **Size:** viewBox at most 640 wide and labels at least 16 px in it. The column is 713 px and
  shrinks on a phone; a 920-wide diagram with 12 px labels rendered at 7 px in the field test.
  (`cli/how-it-works.svg`, 860 wide with 11.5–15 px labels, is too small by this rule.)
- **Light and dark:** an `<img>` SVG cannot follow Starlight's theme toggle (`prefers-color-scheme`
  inside the file follows the OS, not the site). Draw it on a white rounded card with its own
  border, so it reads the same in both themes.

## Motion and screenshots (other skills)

- States GIF, narrated recording, explainer: `docs-clip` (form chosen from `clip-grammar.md`).
- UI-locator screenshots: `capturing-keboola-ui-screenshots`.
- Hub explainer clips: `docs-clip/scripts/explainer.html`, recorded with `record-composite.mjs`.
