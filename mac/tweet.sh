# Runs the shortcut's Scriptable tweet lookup under Node.js and prints its JSON result.
if ! command -v node >/dev/null; then
	echo '{"error":{"message":"HiRes Twitter on macOS needs Node.js. Install it with: brew install node"}}'
	exit 0
fi
node <<'HIRES_JS'
