#!/usr/bin/env bash
# Draws the UML and builds the presentation.
# env: NODE_PATH (pptxgenjs), APPLY_THEME (theme helper script). Needs .tools/plantuml.jar and Java.
set -euo pipefail
cd "$(dirname "$0")"
java -Djava.awt.headless=true -jar ../../.tools/plantuml.jar -tpng ../uml/*.puml
node build.js "기준검토_AI에이전트_시스템설명서.pptx"
