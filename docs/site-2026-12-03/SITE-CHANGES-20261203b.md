# fawcettinnovations.com: changes of 3 December 2026 (delivery 20261203b)

This delivery replaces 20261203a and contains everything that one did.

Built on the live site as it stood on 3 December 2026 at 14:45 Pacific, copied page by page from fawcettinnovations.com
(166 files: every page in the sitemap, the style sheet, the script, the logos and diagrams, llms.txt, robots.txt).
Videos, downloads and PDFs were not copied and are not in this tree. This list is taken from a file-by-file comparison
of that copy with the delivered tree, `fawcettinnovations-site-20261203b.tar`.

- Files copied from the live site: 166. Files delivered: 167.
- Added: 1. Changed: 101. Removed: 0.
- Not touched: layout, CSS, navigation, every image, every other page's wording.
- Words taken out of any page: "Fourteen" (now "Fifteen"), the old branch name, "November" in one heading (now
  "December"), the old revision date and build in llms.txt, sitemap dates, and one sentence on the architecture page
  that named the same branch twice. Nothing else was removed.

**Install by extracting over the document root. Do not sync with deletion.** The tree does not hold the site's videos,
downloads or the private visitors page, and a sync that deletes would remove them.

## Added

- `worldshepherd.html`: the WorldShepherd case study. What WorldShepherd is, the 2,000,000-ticket run of 3 December on
  six machines in Seattle and New York (the numbers, and what each machine won), how each machine throttles its own
  side from the measured performance of the other side, and what the conversion kept and replaced.

## Removed

None.

## Changed in content

- `index.html`: one new card in "The same system runs databases, AI training and the Internet's own protocols":
  "Control over what an AI may do, under load", 2,000,000, each won once, linking to the case study. "Fourteen systems"
  is "Fifteen systems".
- `conversions.html`: a row for WorldShepherd in the record. The heading says fifteen systems.
- `evidence.html`: a row for the load test at the top of the current results. The heading says December 2026.
- `croakos-architecture.html`: section 3 (Roles) gains three paragraphs: a Role names the families it sets and its
  administrator sets what a write does when nobody reads; a machine is up while it keeps saying so; flow control
  belongs to the sender, with the load result. The same text is in the repository as
  `docs/CroakOS-End-to-End-Architecture-2026-12-03p.md`. The rest of the page is still revision k.
- `magnum-croakus.html`: the book as the generator builds it now. Chapter 3 gains the load result; chapter 17a gains
  three sections (a role names the families it sets; a machine is up while it keeps saying so; each sender paces
  itself). Nothing else in the book changed.
- `spec-08-election.html`: a current-implementation clause, "A machine that is up".
- `spec-13-failure.html`: a current-implementation clause, "Slow is not gone".
- `spec-09-memory.html`: a current-implementation clause, "A write nobody reads".
- `get-started.html` (2 places), `overview.html`, `press.html`, `croakos-talk.html`: fourteen systems is fifteen.
- `llms.txt`: a line for the new page; the three rules; revision 2026-12-03, build fdf-2026-12-03-r63.
- `sitemap.xml`: the new page; lastmod 2026-12-03 on every changed page.

## Changed on every page that has them (87 pages changed only in these two ways)

- The footer's Applications column lists WorldShepherd, after Ribbit-LISP.
- GitHub links name the working branch `worldshepherd-ribbit-20261124` in place of `communicator-keys-20261124`,
  including the footnote at the bottom of the home page. All 52 files and folders the site links to exist on that branch.

## Not in this delivery

- The demonstration video of 3 December. It is not on the site and no page links to it.
