#!/bin/sh
# Install into user-local paths; no root, login, network or Python package resolution.
set -eu
base="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
bin="$HOME/.local/bin"
python3 -c "import gi; gi.require_version('Gtk','4.0'); from gi.repository import Gtk" || {
  echo 'Install Python 3, PyGObject and GTK4 first (see README).' >&2; exit 1;
}
mkdir -p "$data/localcite/app" "$bin" "$data/applications"
cp -R "$base/localcite" "$data/localcite/app/"
cat > "$bin/localcite" <<'EOF'
#!/bin/sh
data="${XDG_DATA_HOME:-$HOME/.local/share}"
PYTHONPATH="$data/localcite/app${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m localcite "$@"
EOF
chmod +x "$bin/localcite"
sed "s|^Exec=localcite gui|Exec=$bin/localcite gui|" "$base/data/io.github.lightjunction.LocalCite.desktop" > "$data/applications/io.github.lightjunction.LocalCite.desktop"
echo 'Installed LocalCite. Run ~/.local/bin/localcite gui or open LocalCite in your app menu.'
