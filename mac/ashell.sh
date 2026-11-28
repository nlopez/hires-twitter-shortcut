# Runs an a-Shell command line (read from stdin) with the macOS equivalents of
# a-Shell's ~/Documents folder and built-ins.
cd "$D" || exit 0
if ! command -v ffmpeg >/dev/null; then
	osascript -e 'display alert "HiRes Twitter needs ffmpeg" message "Install it with: brew install ffmpeg"' >/dev/null
	exit 0
fi
hideKeyboard() { :; }
clear() { :; }
cmd=$(cat | sed -e 's#~/Documents#"$D"#g' -e 's/&> |/2>\&1 |/g' -e 's/open shortcuts://g')
eval "$cmd" >>"$D/tw_shell.log" 2>&1
exit 0
