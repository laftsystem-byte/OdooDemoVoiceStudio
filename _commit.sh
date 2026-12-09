cd /c/Users/Asmaa/Downloads/OdooDemoVoiceStudio
git add .
git status -sb
git commit --trailer "Co-authored-by: Cursor <cursoragent@cursor.com>" -m "$(cat <<'EOF'
OdooDemoVoiceStudio - Egyptian Arabic Voiceover Generator

EOF
)"
git status -sb
