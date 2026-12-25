. trial/lib.sh
say node and vitest
IMG=node:22-bookworm; docker pull -q $IMG
W=$(mktemp -d); mkdir "$W/out"
printf '{"name":"t","private":true,"type":"module","devDependencies":{"vitest":"^3"}}' > "$W/package.json"
printf 'import {test,expect} from "vitest"\ntest("red",()=>expect(1).toBe(2))\ntest("boom",()=>{throw new TypeError("x")})\n' > "$W/a.spec.ts"
docker run --rm $SAFE -e HOME=/tmp -v "$W":/work -w /work $IMG npm install --no-audit --no-fund 2>&1 | tail -3
docker run --rm $SAFE --network none -e HOME=/tmp -v "$W":/work -w /work $IMG npx --offline vitest run a.spec.ts --reporter=junit --outputFile=out/r.xml 2>&1 | tail -5
grep -E 'testsuite |testcase|<failure|<error' "$W/out/r.xml" | cut -c1-200
say playwright
IMG=mcr.microsoft.com/playwright:v1.55.0-noble; time docker pull -q $IMG
W=$(mktemp -d)
printf '{"name":"t","private":true,"devDependencies":{"@playwright/test":"1.55.0"}}' > "$W/package.json"
printf 'const {test,expect}=require("@playwright/test"); const http=require("http");\ntest("page",async({page})=>{const s=http.createServer((q,r)=>r.end("<h1>hi</h1>")).listen(3111); await page.goto("http://localhost:3111"); await expect(page.locator("h1")).toHaveText("bye",{timeout:2000}); s.close()})\n' > "$W/a.spec.js"
docker run --rm $SAFE -e HOME=/tmp -v "$W":/work -w /work $IMG npm install --no-audit --no-fund 2>&1 | tail -2
docker run --rm $SAFE --network none -e HOME=/tmp -v "$W":/work -w /work $IMG npx --offline playwright test a.spec.js --reporter=junit 2>&1 | grep -E 'testcase|<failure|testsuite |Error' | cut -c1-200 | head -8
