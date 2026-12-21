# Pitfalls and fixes

## Browser and access

- **The page asks for a login.** Claude in Chrome uses the user's own Chrome, so have them sign in there. The desktop app's built-in browser has separate sign-ins.
- **Cookies come up empty.** The login is in another Chrome profile. `check_tools.sh` lists them; `chrome://version` shows the current one as "Profile Path".
- **The browser tool refuses to return a URL or token.** That is deliberate. Keep tokens inside the page and save data as a file download.
- **Long results are cut off.** Return counts and summaries, or download the data as a file.
- **A second download from the same tab never arrives.** Chrome blocks it until allowed. Use a new tab.
- **A long scroll loop freezes the page.** Use short steps in separate calls.
- **Opening lessons marks them as watched** on some platforms. Read the page's data instead, and tell the user if progress moved.

## Downloads

- **403 from a video host.** Usually a missing `Referer`, or an expired link. Links last from hours to about a day: fetch them right before use.
- **yt-dlp suddenly fails on every site.** Update it. Sites change often.
- **A video has no sound, or the download is an `.f123.mp4`.** Only one of the two streams finished. Delete it and download again.
- **A download is shorter than the listed length.** Some hosts list the length before trimming.
- **`CERTIFICATE_VERIFY_FAILED`** with Python from python.org on a Mac: run `Install Certificates.command` in its Applications folder.

## Transcripts

- See `whisper.md` for garbled, silent or repeating transcripts.
- **Two lessons share a video.** `transcript_check.py` finds them. Write one in full and point to it from the other.

## Agents

- **Agents write to different places.** Put one exact path in the brief.
- **A checker reports 0 corrections.** Check that it opened the source. "Do the checking yourself; do not hand it on" prevents most of these.
- **Notes are thin.** The size guide in the brief and "read in full, do not sample" fix most of it.
- **A usage limit hits in the middle.** Let running agents finish, then see what is on disk and launch only what is missing.
- **A page was written before a note it cites was corrected.** Tell its checker which note changed.

## Git

- **`git push` fails with HTTP 400 on a large repo:** `git config http.postBuffer 524288000`.
- **Something private was committed.** If it was never pushed, rewrite the commit. If it was, treat it as seen, and replace any secret.
