# course-to-kb

A [Claude Code](https://claude.com/claude-code) skill that turns hours of video, calls and PDFs into a knowledge base you can search and ask questions of.

Give it a folder of files, a YouTube playlist, Loom links, or a course you belong to. You get:

- **Notes on every lesson**, with timestamps back to the original
- **Topic pages** built around what you want to do, with every claim cited
- **An overview, a glossary, and an honest list of what's missing**
- **Full transcripts**, made on your own computer

One agent writes each file and a different one checks it against the source, because first drafts from machine transcripts get numbers and names wrong.

It works for any subject: a cooking course, lecture recordings, a podcast, training videos, a language class.

> [!WARNING]
> Some sites don't allow downloading, and could restrict your account for it. Check their terms and decide for yourself.

## Install

You need Claude Code and a Mac. Linux should mostly work but hasn't been tested.

```bash
git clone https://github.com/sydylan/course-to-kb.git ~/.claude/skills/course-to-kb
```

Start a new Claude Code session and say what you want:

> Make a knowledge base from the videos in ~/Movies/pottery-class. I want to be able to throw a decent bowl without rewatching them.

Claude checks which tools are missing (ffmpeg, whisper.cpp and a 1.6 GB speech model, plus yt-dlp for online sources) and offers to install them.

## What it can read

| Source | Notes |
|---|---|
| Video, audio, PDF, Markdown, text, captions | Any folder. Word and PowerPoint files need saving as PDF first |
| YouTube videos and playlists | |
| Loom links | Ones you can open without signing in |
| Skool and Whop courses | Ones you're a member of. Needs [Claude in Chrome](https://claude.com/chrome). These depend on how the sites work today and may break |

## Good to know

- **It can use a lot of your Claude plan.** Every file is written and then checked by separate agents. For a long course, ask for one section first. If you hit a limit, say "continue" later and it picks up from what's on disk.
- **What stays on your computer:** the videos, audio and transcription. Claude does read the transcripts and documents to write the notes, and still images from recordings where nobody speaks, so those go to Anthropic like anything else you show Claude.
- **Your logins:** you sign in yourself. For Skool, and for YouTube videos that need a login, the downloader (yt-dlp) reads the cookies of your Chrome profile. For Skool that means a temporary copy of all of them; only Skool's are used, and the copy is deleted straight away.
- **It isn't perfect.** Check the original before acting on anything important.

## Other things to ask for

- "Just transcribe these and make one PDF." (The PDF needs Google Chrome.)
- "Pull out every question people asked on these calls, most common first."
- "Add these three new videos to my knowledge base."

## What's inside

```
SKILL.md       the procedure Claude follows
scripts/       collecting, transcribing, searching and checking; plain Python, usable on their own
templates/     instructions for the writing and checking agents, and the files a new knowledge base starts with
references/    detail per platform and per output, and fixes for known problems
tests/         python3 -m unittest discover tests
```

MIT licensed. Not affiliated with Anthropic, YouTube, Loom, Skool or Whop.
