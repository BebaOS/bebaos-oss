#!/usr/bin/env bash
# Tai nhanh ISO / file lon cua BebaOS: chia thanh nhieu manh tai song song (engine Python tools/tai-nhanh.py).
# Khong phu thuoc trinh duyet, khong can cai aria2/Homebrew (chi can Python 3, co san tren Mac).
#
#   tools/tai-nhanh.sh                      # ban Desktop cua lan build ISO moi nhat tren GitHub
#   tools/tai-nhanh.sh desktop|minimal|server [run_id]   # chon ban
#   tools/tai-nhanh.sh <URL>                # tai thang mot duong link (bat ky trinh duyet nao copy ra)
#   them thu muc luu o cuoi, vi du: tools/tai-nhanh.sh desktop ~/Desktop
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${BEBA_REPO:-BebaOS/bebaos-oss}"
PY="$HERE/tai-nhanh.py"
command -v python3 >/dev/null || { echo "Can Python 3." >&2; exit 1; }
die() { echo "Loi: $*" >&2; exit 1; }

A1="${1:-desktop}"; OUT="$HOME/Downloads"
last="${!#:-}"; [ $# -ge 1 ] && [ -d "$last" ] && { OUT="$last"; set -- "${@:1:$(($#-1))}"; A1="${1:-desktop}"; }

case "$A1" in
  http://*|https://*)
    exec python3 "$PY" --url "$A1" --out-dir "$OUT" ;;
  desktop|minimal|server)
    command -v gh >/dev/null || die "can GitHub CLI (gh). Cai: brew install gh && gh auth login"
    RUN="${2:-$(gh run list --repo "$REPO" --workflow build-iso.yml --limit 1 --json databaseId -q '.[0].databaseId' 2>/dev/null)}"
    [ -n "$RUN" ] || die "khong tim duoc lan build nao tren GitHub"
    echo "Lan build $RUN, ban $A1 - cho build xong neu dang chay..."
    gh run watch "$RUN" --repo "$REPO" --interval 60 >/dev/null 2>&1
    conc=$(gh run view "$RUN" --repo "$REPO" --json jobs -q ".jobs[]|select(.name|contains(\"$A1\"))|.conclusion")
    [ "$conc" = success ] || die "ban $A1 cua lan build $RUN chua thanh cong (trang thai: ${conc:-?})"
    exec python3 "$PY" --gh-run "$RUN" --edition "$A1" --repo "$REPO" --out-dir "$OUT" ;;
  -h|--help|help)
    sed -n '2,10p' "$0"; exit 0 ;;
  *)
    die "khong hieu '$A1'. Dung: desktop | minimal | server | <URL>" ;;
esac
