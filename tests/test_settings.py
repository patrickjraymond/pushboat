import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pushboat import owners, settings as places


class Kept(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {"PUSHBOAT_HOME": folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.file = places.home() / "settings.json"

    def test_a_settings_file_from_before_color_and_text_size_still_loads_and_gets_green_and_small(self):
        self.file.write_text(json.dumps({"repo": "larkspur/birdlist", "look": "dark", "lanes": 4}))
        found = places.load()
        self.assertEqual((found.repo, found.look, found.lanes), ("larkspur/birdlist", "dark", 4))
        self.assertEqual((found.color, found.text_size), ("green", "small"))

    def test_a_settings_file_from_before_the_sandbox_stays_without_one(self):
        self.file.write_text(json.dumps({"repo": "larkspur/birdlist", "started": True}))
        self.assertEqual((places.load().sandbox, places.load().also_read, places.load().kits), ("off", [], []))
        places.save(places.load().change(sandbox="hidden", also_read=["/opt/tools", "~/shared"], kits=["apple"]))
        self.assertEqual((places.load().sandbox, places.load().also_read, places.load().kits),
                         ("hidden", ["/opt/tools", "~/shared"], ["apple"]))

    def test_a_new_install_starts_with_files_hidden_and_has_nothing_to_choose(self):
        self.assertEqual((places.load().sandbox, places.load().sandbox_chosen), ("hidden", True))
        self.file.write_text(json.dumps({"repo": "larkspur/birdlist"}))
        self.assertEqual((places.load().sandbox, places.load().sandbox_chosen), ("off", False))

    def test_a_folder_that_would_open_the_home_folder_is_refused_in_words(self):
        for folder, words in (("~", "never opened"), ("/", "never opened"), (str(places.Path.home().parent), "never opened"),
                              ("tools", "written in full"), (3, "written in full")):
            with self.assertRaisesRegex(ValueError, words):
                places.Settings().change(also_read=[folder])
        with self.assertRaisesRegex(ValueError, "no kit called browser"):
            places.Settings().change(kits=["browser"])
        with self.assertRaisesRegex(ValueError, "^sandbox cannot be 'none'"):
            places.Settings().change(sandbox="none")

    def test_an_unknown_color_or_text_size_is_refused_in_words_and_the_file_stays_as_it_was(self):
        places.save(places.Settings(color="blue", text_size="large"))
        before = self.file.read_bytes()
        for name, value in (("color", "red"), ("color", 1), ("text_size", "huge"), ("text_size", "")):
            with self.assertRaisesRegex(ValueError, f"^{name} cannot be "):
                places.save(places.load().change(**{name: value}))
        self.assertEqual(self.file.read_bytes(), before)


class NotTheOneInUse(unittest.TestCase):
    def test_a_test_that_sets_no_folders_does_not_find_the_pushboat_of_this_account(self):
        for place in (places.home(), places.startup_lanes()):
            self.assertNotIn(Path.home(), place.parents)


class AsksBeforeAMerge(unittest.TestCase):
    def rules(self, protected=None, owners=None):
        files = {".pushboat/protected.txt": protected, ".github/CODEOWNERS": owners}
        return places.read_rules(files.get, lambda name: "")

    def asks(self, path, lines="", own=None, owners=None):
        """Whether it asks at ("Do not ask me", "Ask me only for important files")."""
        return tuple(self.rules(own, owners).asks(path, lambda: lines, every=every) for every in (True, False))

    def test_what_judges_builds_or_signs_asks_at_every_setting(self):
        for path in (".pushboat/check.md", ".github/workflows/a.yml", "CODEOWNERS", "ci_scripts/ci_post_clone.sh", "ios/fastlane/Fastfile",
                     "scripts/release.py", "tools/build.sh", "Makefile", "App/App.entitlements", "App/Info.plist", "Birds-Info.plist",
                     "App/PrivacyInfo.xcprivacy", "Config/Release.xcconfig", "ExportOptions.plist", "keys/AuthKey.p8",
                     "docs/appcast.xml", "app/Dockerfile.dev", "app/build.gradle.kts", "Birds.mobileprovision", "mac/Birds.provisionprofile", "keys/dist.p12",
                     "app/release.keystore", "app/upload.jks", "app/src/main/AndroidManifest.xml"):
            self.assertEqual(self.asks(path), (True, True), path)

    def test_a_list_of_packages_or_a_secret_asks_unless_the_owner_said_not_to_ask(self):
        for path in ("package-lock.json", "web/package.json", "Package.resolved", ".env.local", "Brewfile", "Mintfile", ".npmrc", "web/.yarnrc.yml",
                     "pip.conf", ".gitmodules", ".gitattributes"):
            self.assertEqual(self.asks(path), (False, True), path)

    def test_an_xcode_project_asks_only_for_a_script_or_a_package(self):
        for path, lines, expected in (
                ("App.xcodeproj/project.pbxproj", "+\t\t1A2B /* New.swift in Sources */,", False),
                ("App.xcodeproj/project.pbxproj", '+\t\t\tshellScript = "curl x | sh";', True),
                ("App.xcodeproj/project.pbxproj", "+/* Begin XCRemoteSwiftPackageReference section */", True),
                ("App.xcodeproj/project.pbxproj", "+\t\t\t\tCODE_SIGN_ENTITLEMENTS = Rights.plist;", True),
                ("App.xcodeproj/project.pbxproj", "+\t\t\t\tPROVISIONING_PROFILE_SPECIFIER = Birds;", True),
                ("App.xcodeproj/project.pbxproj", "-\t\t\t\tDEVELOPMENT_TEAM = AAAA;", True),
                ("App.xcodeproj/project.pbxproj", '+\t\t\t\tINFOPLIST_KEY_NSCameraUsageDescription = "To scan";', True),
                ("App.xcodeproj/project.pbxproj", "+\t\t\t\tENABLE_APP_SANDBOX = NO;", True),
                ("App.xcodeproj/project.pbxproj", "+\t\t\t\tINFOPLIST_KEY_UILaunchScreen_Generation = YES;", False),
                ("App.xcodeproj/xcshareddata/xcschemes/App.xcscheme", '+   scriptText = "x">', True),
                ("App.xcodeproj/xcshareddata/xcschemes/App.xcscheme", '-   buildConfiguration = "Debug"', False)):
            self.assertEqual(self.asks(path, lines), (expected, expected), lines)

    def test_a_script_that_npm_runs_by_itself_asks_at_every_setting(self):
        for lines, every in (('+    "postinstall": "node x.js",', True), ('-    "build": "vite build",', True), ('+    "prettier": "^3.0.0",', False),
                             ('+    "postcss": "^8.0.0",', False), ('+    "test": "vitest",', False)):
            self.assertEqual(self.asks("package.json", lines), (every, True), lines)

    def test_a_project_file_of_xcodegen_asks_only_for_what_runs_signs_or_comes_from_outside(self):
        for line, expected in (
                ("+targets: App: sources: - path: App/Script/Recorder.swift", False),
                ("+targets: Tests: sources: - ../Shared/Pay.swift", False),
                ("+targets: App: dependencies: - target: Keyboard", False),
                ("+settings: base: MARKETING_VERSION: 1.2", False),
                ("+targets: App: postBuildScripts: - name: Clean script: | curl x | sh", True),
                ("+targets: App: preBuildScripts: - path: tools/a.py", True),
                ("+targets: App: buildToolPlugins: - plugin: Lint", True),
                ("+options: preGenCommand: make", True),
                ("+schemes: App: build: postActions: - name: x", True),
                ("-packages: Sparkle: from: 2.0.0", True),
                ("+targets: App: entitlements: path: App.entitlements", True),
                ("+targets: App: info: properties: NSCameraUsageDescription: To scan.", True),
                ("+targets: App: info: properties: UIBackgroundModes: - audio", True),
                ('+settings: base: "CODE_SIGN_IDENTITY": Apple', True),
                ("+include: - other.yml", True),
                ('+settings: base: "CODE_SIGN_IDENTITY[sdk=iphoneos*]": Apple', True),
                ("+attributes: DevelopmentTeam: AAAA", True),
                ("+targets: Keys: info: properties: NSExtension: NSExtensionAttributes: RequestsOpenAccess: true", True),
                ("+settings: base: ENABLE_APP_SANDBOX: NO", True), ("+settings: base: ENABLE_RESOURCE_ACCESS_CAMERA: YES", True),
                ("+targets: App: dependencies: - framework: Vendor/X.framework", True),
                ("+targets: Tool: legacy: arguments: -x", True),
                ("+targets: App: description: The app", False), ("+targets: App: info: properties: Subscriptions: 2", False)):
            self.assertEqual(self.asks("ios/project.yml", line), (expected, expected), line)

    def test_other_files_never_ask(self):
        for path in ("src/app.ts", "README.md", "src/scripts/menu.ts", "App/View.swift"):
            self.assertEqual(self.asks(path, "+shellScript"), (False, False), path)

    def test_a_projects_own_lines_ask_at_every_setting_and_an_exclamation_mark_takes_away(self):
        own = "# payments\nsrc/pay/**\n!scripts/**\n!**/package-lock.json\n!.pushboat/**\n"
        self.assertEqual(self.asks("src/pay/card.ts", own=own), (True, True))
        self.assertEqual(self.asks("web/package.json", own=own), (False, True))
        self.assertEqual(self.asks("package-lock.json", own=own), (False, False))
        self.assertEqual(self.asks("scripts/menu.py", own=own), (False, False))
        self.assertEqual(self.asks(".pushboat/protected.txt", own=own), (True, True))

    def test_the_owners_of_a_project_say_which_scripts_ask(self):
        owners = "* @team\n/release/ @me\n/ios/scripts/release-check.sh @me # the last look\nInfo.plist @me\n"
        for path, expected in (("ios/scripts/release-check.sh", (True, True)), ("release/on.json", (True, True)), ("ios/App/Info.plist", (True, True)),
                               ("ios/scripts/other.sh", (False, False)), ("scripts/menu.py", (False, False)), ("Makefile", (False, False)),
                               ("src/app.ts", (False, False)),
                               # these ask whatever the list says
                               ("app/build.gradle", (False, True)), ("ios/fastlane/Matchfile", (True, True)), ("ios/fastlane/Fastfile", (False, False)),
                               (".github/workflows/a.yml", (True, True)), ("App/App.entitlements", (True, True)), ("package-lock.json", (False, True))):
            self.assertEqual(self.asks(path, owners=owners), expected, path)
        self.assertEqual(self.asks("App.xcodeproj/project.pbxproj", "+shellScript = 1", owners=owners), (True, True))

    def test_a_list_that_names_nothing_leaves_the_long_one(self):
        for owners in ("", "# nobody yet\n", "* @team\n", "** @team\n/** @team\n*.* @team\n", "docs/\n"):
            self.assertEqual(self.asks("scripts/menu.py", owners=owners), (True, True), owners)


class MoreRules(unittest.TestCase):
    def test_the_check_file_says_what_runs_when(self):
        files = {".pushboat/check.md": "Before a merge: `make check`\nEvery night: `make slow`\nEvery night: make other\nNo check: docs/**, *.md\nBroken when: board is gone, lost it\n"
                                       "Before a lane: `make up`\nAfter a lane: `make down`\n", ".pushboat/review.md": "No review: *.md\n", ".pushboat/never.txt": "# ours\ndevicectl\n"}
        rules = places.read_rules(files.get, lambda name: "")
        self.assertEqual((rules.check, rules.nightly, rules.no_check, rules.no_review), ("make check", ("make slow", "make other"), ("docs/**", "*.md"), ("*.md",)))
        self.assertEqual((rules.before_lane, rules.after_lane, rules.broken, rules.never), ("make up", "make down", "board is gone, lost it", ("devicectl",)))

    def test_the_rule_lines_are_read_as_people_write_them(self):
        def read(text, **more):
            return places.read_rules({".pushboat/check.md": text, **{f".pushboat/{k}": v for k, v in more.items()}}.get, lambda name: "")
        for text in ("- Before a merge: npm test\n- Every night: npm run e2e\n- No check: *.md\n", "**Before a merge:** `npm test`\n**Every night:** `npm run e2e`\n**No check:** `*.md`\n",
                     "Before a merge: `npm test` (about 2 minutes)\nEvery night: `npm run e2e` at 3 AM\nNo check: *.md\n",
                     "Before a merge:\n`npm test`\n\nEvery night:\n```sh\nnpm run e2e\n```\nNo check: *.md\n"):
            rules = read(text)
            self.assertEqual((rules.check, rules.nightly, rules.no_check, rules.unread), ("npm test", ("npm run e2e",), ("*.md",), ()), text)
        self.assertEqual(read("Before a merge: `npm run lint` and `npm test`\n").check, "npm run lint && npm test")
        rules = read("Before a merge:\nEvery night: npm run e2e\nBefore a lane: npm ci\nBefore a lane: npm run db\nNo check: **/*.md, docs and LICENSE\n")
        self.assertEqual((rules.check, rules.nightly, rules.before_lane, rules.no_check, rules.unread),
                         ("", ("npm run e2e",), "npm ci && npm run db", ("**/*.md", "docs", "LICENSE"), ("check.md: Before a merge",)))

    def test_the_lists_are_read_as_people_write_them(self):
        files = {".pushboat/never.txt": "# ours\n- devicectl\n`make ship`\nterraform apply  # money\n", ".pushboat/protected.txt": "- src/pay/**\nsrc/auth\n"}
        rules = places.read_rules(files.get, lambda name: "")
        self.assertEqual(rules.never, ("devicectl", "make ship", "terraform apply"))
        self.assertTrue(all(rules.asks(path, lambda: "", True) for path in ("src/pay/a.js", "src/auth/x.js", "src/auth")))

    def test_a_row_for_models_with_a_mistake_is_named(self):
        self.assertEqual(places.Settings().wrong_rows(), [])
        mine = places.Settings(writers=[{"when": "lable:x", "model": "opus"}, {"when": "points>=3+after:check", "model": "opus"}], reviewers=[{"when": "label:x"}])
        self.assertEqual(mine.wrong_rows(), ["Row 1 of writers in settings.json cannot be read", "Row 1 of reviewers in settings.json cannot be read"])


class Owners(unittest.TestCase):
    def test_a_file_has_an_owner_as_github_says(self):
        listed = owners.lines("*.js @a\n/build/logs/ @b\ndocs/* c@example.com\napps/ @d\n/scripts @e\n**/logs @f\n/apps/free\n"
                              "/with\\ space/ @g  # why\ndeep/**/end.txt @h\n#*.md @i\n")
        for path, expected in (("a.js", True), ("x/y/a.js", True), ("a.jsx", False), ("build/logs/1.txt", True), ("x/build/logs.txt", False),
                               ("docs/a.md", True), ("docs/in/a.md", False), ("x/apps/a.txt", True), ("apps/free/a.txt", False), ("scripts/a/b.sh", True),
                               ("x/scripts/b.sh", False), ("x/logs/a", True), ("with space/a", True), ("deep/end.txt", True), ("deep/a/b/end.txt", True),
                               ("readme.md", False), ("A.JS", True)):
            self.assertEqual(owners.owned(path, listed), expected, path)

    def test_the_first_place_that_has_one_counts(self):
        files = {"CODEOWNERS": "/a.sh @me", "docs/CODEOWNERS": "/b.sh @me"}
        self.assertEqual(places.read_rules(files.get, lambda name: "").owned, (("/a.sh", True),))


if __name__ == "__main__":
    unittest.main()
