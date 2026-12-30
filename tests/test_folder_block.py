"""A block on a folder stops the commands that write there by download, by unpacking, with patch, or from inside it
(pushd, git -C), in Bash and in PowerShell. Reading the folder, or packing it, still goes through."""

import unittest

from tests.helpers import Project
from nsit import pwsh, shell

WRITES = """
curl -o src/billing/rates.json https://example.com/rates.json
curl -sSLo src/billing/rates.json https://example.com/r
curl -fsSL https://example.com/r --output=src/billing/rates.json
curl https://example.com/r --output-dir src/billing -O
curl --output-dir src/billing -o rates.json https://example.com/r
cd src/billing && curl -O https://example.com/rates.json
wget -O src/billing/rates.json https://example.com/r
wget -qO src/billing/rates.json https://example.com/r
wget -P src/billing https://example.com/rates.json
wget --directory-prefix=src/billing https://example.com/rates.json
cd src/billing && wget https://example.com/rates.json
tar -xzf a.tgz -C src/billing
tar -C src/billing -xzf a.tgz
tar xzf a.tgz -C src/billing
tar xfC a.tar src/billing
tar --extract --file=a.tar --directory=src/billing
curl -L https://example.com/a.tgz | tar xz -C src/billing
tar xf a.tar src/billing/a.js
tar czf src/billing/docs.tgz docs
cd src/billing && tar xf ../../a.tar
unzip a.zip -d src/billing
unzip -oq a.zip -d src/billing
cd src/billing && unzip ../../a.zip
7z x a.7z -osrc/billing
gunzip src/billing/data.json.gz
gzip -9 src/billing/data.json
patch src/billing/a.js < fix.patch
patch src/billing/a.js fix.patch
patch -p1 -d src/billing < fix.patch
patch -d src/billing -p1 -i ../../fix.patch
cat fix.patch | patch --directory=src/billing -p1
git apply --directory=src/billing fix.patch
git apply --directory src/billing fix.patch
git -C src/billing apply ../../fix.patch
git -C src/billing rm a.js
git -C src/billing checkout -- a.js
git -C src/billing checkout .
git -C src/billing restore a.js
git -C src/billing clean -fd
git -C src -C billing rm a.js
git clean -fd -enode_modules src/billing
git -C src/billing checkout ./Makefile
git -c core.autocrlf=false rm src/billing/a.js
prettier -w src/billing
npx prettier -w src/billing/a.js
yarn prettier -w src/billing
pnpm exec prettier -w src/billing
zip -r src/billing/docs.zip docs
zip -FF docs/a.zip --out src/billing/b.zip
gofmt -w src/billing
pushd src/billing && rm a.js
pushd src/billing; rm a.js; popd
pushd src && pushd billing && touch b.js
find src/billing -name '*.gz' -exec gunzip {} +
ls src/billing/*.gz | xargs gunzip
""".strip().splitlines()

READS = """
curl https://example.com/r
curl -o docs/rates.json https://example.com/src/billing/r
curl -T src/billing/a.js https://example.com/upload
curl -d @src/billing/a.json -o /dev/null https://example.com
curl -o - https://example.com/src/billing/a.js
cat src/billing/urls.txt | xargs curl -O
wget -i src/billing/urls.txt -P docs
wget -O - https://example.com/src/billing/a.js
wget --spider -P src/billing https://example.com/a
tar czf billing.tgz src/billing
tar -czf - src/billing | ssh host 'cat > b.tgz'
tar -czf /tmp/b.tgz -C src/billing .
tar tf src/billing/a.tar
tar xOf a.tar src/billing/a.js
tar xf src/billing/a.tar -C docs
tar xf a.tar --exclude src/billing
find src/billing -name '*.js' -exec tar -rf /tmp/b.tar {} +
ls src/billing | xargs tar czf billing.tgz
zip -r billing.zip src/billing
zip -sf src/billing/a.zip
zip -T src/billing/a.zip
zip -FF src/billing/a.zip --out docs/b.zip
unzip -l a.zip -d src/billing
unzip src/billing/a.zip -d docs
unzip -p src/billing/a.zip x.txt
7z a billing.7z src/billing
7z l src/billing/a.7z
gzip -c src/billing/a.js > a.gz
gunzip -t src/billing/a.gz
zcat src/billing/a.gz
patch docs/a.md < src/billing/a.patch
patch --dry-run -d src/billing -p1 < fix.patch
git apply --check --directory=src/billing fix.patch
git apply --stat src/billing/a.patch
git -C src/billing log
git -C src/billing diff a.js
git -C src/billing checkout main
git -C src/billing checkout v1.2.0
git -C src/billing checkout release/2.x
ls src/billing/*.patch | xargs git apply
npm run prettier -w src/billing
pnpm -w run prettier src/billing
git -C src/billing clean -nd
git -C src/billing status
git -C docs rm a.md
prettier --check src/billing
prettier -c src/billing
grep -w total src/billing/a.js
grep prettier -w src/billing/a.js
gofmt -d src/billing
pushd src/billing && ls && popd && rm -f notes.txt
pushd src/billing; cat a.js; popd; touch b.js
git clean -fd docs
git clean -fd
git -C src/billing checkout -b fix.1
tar xf a.tar
patch -p1 < fix.patch
ls src/billing | xargs gzip -c
""".strip().splitlines()

PS_WRITES = """
Get-ChildItem src/billing | Remove-Item
Get-ChildItem -Path src\\billing -Recurse -Filter *.js | Remove-Item -Force
gci src/billing | Where-Object { $_.Name -like '*.js' } | ri
gci src -Recurse -Filter *.js | del
cd src/billing; gci | rm
Get-Item src/billing/a.js | Remove-Item
'src/billing/a.js' | Remove-Item
gci src/billing | Move-Item -Destination docs
Invoke-WebRequest https://example.com/r -OutFile src/billing/rates.json
iwr -Uri https://example.com/r -OutF src\\billing\\rates.json
Invoke-RestMethod https://example.com/r -OutFile src/billing/rates.json
curl.exe -sSLo src/billing/rates.json https://example.com/r
curl https://example.com/r -OutFile src/billing/rates.json
wget https://example.com/r -OutFile src/billing/rates.json
Expand-Archive a.zip -DestinationPath src/billing
Expand-Archive -Path a.zip -Dest src/billing -Force
Expand-Archive a.zip src/billing
Compress-Archive docs/a.md, docs/b.md src/billing/docs.zip
Compress-Archive docs -DestinationPath src/billing/docs.zip
tar -xf a.tar -C src/billing
git -C src/billing rm a.js
pushd src; git -C billing rm a.js; popd
Push-Location src/billing; Remove-Item a.js
""".strip().splitlines()

PS_READS = """
Get-ChildItem src/billing
Get-ChildItem src/billing | Select-Object Name
Get-ChildItem src/billing | Copy-Item -Destination docs
Get-ChildItem src/billing | Out-File list.txt
Get-ChildItem src/billing; Remove-Item docs/a.md
Push-Location src/billing; ls; Pop-Location; Remove-Item docs/a.md
Get-ChildItem src/billing | Measure-Object; gci docs | Remove-Item
gci -Filter *.log | Remove-Item
gci src -Filter *.log | Remove-Item
Get-Content src/billing/urls.txt | Remove-Item docs/a.md
Invoke-WebRequest https://example.com/src/billing/a.js -OutFile docs/a.js
Invoke-WebRequest https://example.com -InFile src/billing/a.json
Expand-Archive src/billing/a.zip -DestinationPath docs
Compress-Archive src/billing -DestinationPath billing.zip
Compress-Archive -Path src/billing billing.zip
Compress-Archive -Path src/billing/a.js, src/billing/b.js b.zip
Compress-Archive src/billing/a.js , src/billing/b.js b.zip
tar -czf billing.tgz src/billing
""".strip().splitlines()


class FolderBlock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(claude_md="# App\n", files={"src/billing/a.js": "a\n", "docs/a.md": "a\n"})
        cls.addClassCleanup(cls.p.cleanup)
        code, out, err = cls.p.run("add", "--rule", "Leave src/billing alone", "--why", "it is being audited", "--paths", "src/billing/**")
        assert code == 0, out + err

    def denied(self, tool, command):
        out = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": command}) or {}
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"

    def check(self, tool, commands, want):
        for command in commands:
            with self.subTest(command=command):
                # the first look into the folder may bring the rule up as a note, never as a stop
                self.assertEqual(self.denied(tool, command), want, shell.writes(command, tool))

    def test_bash_writes_are_stopped(self):
        self.check("Bash", WRITES, True)

    def test_bash_reads_go_through(self):
        self.check("Bash", READS, False)

    def test_powershell_writes_are_stopped(self):
        self.check("PowerShell", PS_WRITES, True)

    def test_powershell_reads_go_through(self):
        self.check("PowerShell", PS_READS, False)

    def test_odd_command_lines(self):
        for command in ("curl -o", "curl", "wget -O", "wget", "tar", "tar x", "tar -C", "tar xf", "unzip", "unzip -d", "7z", "7z x",
                        "patch", "patch -d", "git", "git -C", "git -C src", "git apply --directory", "gunzip", "pushd", "popd",
                        "popd; popd", "pushd +1", "pushd $X", "prettier -w", "find . -exec", "xargs"):
            with self.subTest(command=command):
                self.assertIsInstance(shell.written(command), list)
                self.assertIsInstance(pwsh.written(command), list)
        for command in ("Expand-Archive", "Expand-Archive -DestinationPath", "iwr -OutFile", "| Remove-Item", "gci | Remove-Item"):
            with self.subTest(command=command):
                self.assertIsInstance(pwsh.written(command), list)

    def test_a_download_is_joined_to_the_folder_it_runs_in(self):
        for command, want in (("cd app && curl -O https://x.com/a/b.json?v=1", [("app/b.json", False)]),
                              ("wget https://x.com/", [("index.html", False)]),
                              ("pushd app && popd && touch a", [("a", False)])):
            with self.subTest(command=command):
                self.assertEqual(shell.written(command), want)


if __name__ == "__main__":
    unittest.main()
