#!/bin/sh
# needs: node 18+, and `npm i jsdom` once for the UI test
cd "$(dirname "$0")" && node regression.test.js && node lab.test.js && node ui.test.js
