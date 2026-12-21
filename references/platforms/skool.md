# Skool

For classrooms the user is a member of. Written in 2026; Skool can change its pages at any time. Needs Claude in Chrome, and the user signed in to Skool.

## What the page holds

Every page carries its data in `<script id="__NEXT_DATA__">`. On a classroom page, `props.pageProps.course` is the tree of lessons; each has `metadata.title`, `desc` (the text and images), `resources`, and one of two kinds of video:

- `videoLink`: hosted elsewhere, nearly always Loom.
- `videoId` without a `videoLink`: hosted by Skool.

A lesson's URL is the classroom URL plus `?md=<module id>`.

## Steps

1. Open the classroom in the user's Chrome and run `scripts/skool_list.js` with the JavaScript tool. It lists every lesson, its video kind and its length.
2. Write `lessons.list`, one per line, in classroom order: `slug|title|<Loom URL or module id>`. Every slug must be different. Leave the last field empty for a lesson without a video. Each lesson keeps the number it gets the first time, so new ones can be added anywhere later.
3. Download:
   ```bash
   python3 SKILL/scripts/skool_download.py --list lessons.list --classroom "<classroom URL>" --out DIR --profile "<Chrome profile>" --captions
   ```
   Tell the user first: for videos hosted by Skool, yt-dlp briefly copies all the cookies of that Chrome profile to a temporary file; only the Skool ones are used, and the file is deleted at once. macOS may ask them to allow it.
4. Save each lesson's text as `NN-slug.md` and any PDFs as `NN-slug.pdf` in the same folder, so they join up with the video. For an image-only lesson, look at the images and describe them in that `NN-slug.md`; image files by themselves are not picked up.
5. `python3 SKILL/scripts/ingest_local.py DIR --out KB/source/raw --course "<name>" --links links.tsv`, where each line of `links.tsv` is `NN-slug`, the lesson URL and its title, separated by tabs.

Try one lesson before the whole list. "NO VIDEO/TOKEN" means the wrong Chrome profile or a lesson without a Skool-hosted video.
