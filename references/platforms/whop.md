# Whop

For courses the user has access to. Written in 2026; Whop can change its app at any time. Needs Claude in Chrome, and the user signed in to Whop.

## How it works

The web app loads everything through `POST /api/graphql/<Operation>`. `scripts/whop_capture.js` records the app's own requests and repeats them for each lesson, inside the page, with the user's session. Courses live under "experiences" (`exp_…` in the URL), and one community can have several.

## Steps

1. Open any lesson and run step 0 of `whop_capture.js` with the JavaScript tool. Then click a *different* lesson, so the app makes its requests.
2. Run steps 1 and 2. Step 2 returns the courses with lesson counts and hours: use it to agree the scope.
3. Run step 3, then 3b until it says finished.
4. Run step 4. It saves `<community>-raw-bundle.json` to Downloads.
5. The same day, because the links in it expire:
   ```bash
   python3 SKILL/scripts/whop_extract.py ~/Downloads/<community>-raw-bundle.json --out KB/source/raw --attachments
   python3 SKILL/scripts/transcribe_missing.py KB/source/raw --bundle ~/Downloads/<community>-raw-bundle.json --prompt "names, terms"
   ```
6. If both finished without errors, delete the bundle: it contains signed links. If something failed, keep it and run them again; if the links have expired, repeat step 4.

To add lessons later, capture again and run the same commands. Known lessons keep their numbers.

Step 5 of the script saves a forum's text through `scripts/recv.py`. Those posts are by members: keep them in `source/raw/`, and don't name members in the notes.

- "Published" is when the lesson was created on Whop; the recording can be older.
- Videos embedded from YouTube or Loom are transcribed from there. Images inside lesson text are marked `[image not captured]`.
- Lessons that unlock later, chat, and documents linked from lessons are not captured. List them in `kb/gaps.md`.
