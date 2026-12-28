#!/bin/zsh
cd "$(dirname "$0")" || exit 1
for python in .venv/bin/python python3; do
    if "$python" -c 'import langgraph.graph' 2>/dev/null; then
        exec "$python" -B show.py --port 0 "$@"
    fi
done
echo 'Установите зависимости по инструкции в README.md или откройте docs/Rule-Hunter-Demo.html в браузере.'
