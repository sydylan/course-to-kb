#!/bin/bash
# Report what this machine has for a build, and how to install what is missing.
#   bash scripts/check_tools.sh
# Always exits 0; read the output.
ok()   { printf '  ok        %-16s %s\n' "$1" "$2"; }
miss() { printf '  MISSING   %-16s %s\n' "$1" "$2"; }
opt()  { printf '  optional  %-16s %s\n' "$1" "$2"; }
have() { command -v "$1" >/dev/null 2>&1; }

if [ "$(uname)" = Darwin ]; then
  mac=1; get="brew install"
  have brew || miss brew "https://brew.sh (the install commands below use it)"
else
  mac=; get="sudo apt install"
fi

echo "Needed for video and audio"
have ffmpeg && have ffprobe && ok ffmpeg "$(command -v ffmpeg)" || miss ffmpeg "$get ffmpeg"
if have whisper-cli; then ok whisper-cli "$(command -v whisper-cli)"
elif [ -n "$mac" ]; then miss whisper-cli "brew install whisper-cpp"
else miss whisper-cli "build it from https://github.com/ggml-org/whisper.cpp"; fi
M="$HOME/.cache/whisper-cpp/ggml-large-v3-turbo.bin"
if [ -s "$M" ]; then ok "whisper model" "$M"
else miss "whisper model" "about 1.6 GB: mkdir -p ~/.cache/whisper-cpp && curl -L --fail -o $M https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin"; fi

echo "Needed for online sources (YouTube, Loom, Skool, Whop)"
have yt-dlp && ok yt-dlp "$(command -v yt-dlp)" || miss yt-dlp "$([ -n "$mac" ] && echo 'brew install yt-dlp' || echo 'python3 -m pip install -U yt-dlp')"

echo "Needed for PDFs"
python3 -c 'import pypdf' 2>/dev/null && ok pypdf "" || miss pypdf "python3 -m pip install --user pypdf$(python3 -c 'import os,sysconfig; print(" --break-system-packages" if os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED")) else "")')"
if have pdftoppm; then ok pdftoppm "page images"
elif [ -n "$mac" ] && have swiftc; then ok "page images" "with the bundled Swift renderer"
else miss pdftoppm "$([ -n "$mac" ] && echo 'brew install poppler' || echo 'sudo apt install poppler-utils')"; fi

echo "Optional"
have gh && ok gh "$(command -v gh)" || opt gh "to back the knowledge base up to a private GitHub repo: $get gh"
if [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ] || have google-chrome || have chromium; then ok Chrome "for transcript PDFs, Skool and Whop"
else opt Chrome "to make transcript PDFs, and for Skool and Whop: https://www.google.com/chrome"; fi
if [ -n "$mac" ] && [ -d "$HOME/Library/Application Support/Google/Chrome" ]; then
  ok "Chrome profiles" "$(ls "$HOME/Library/Application Support/Google/Chrome" | grep -E '^(Default|Profile [0-9]+)$' | tr '\n' ',' | sed 's/,$//')"
fi
echo "Free disk space: $(df -h "$HOME" | awk 'NR==2{print $4}')"
exit 0
