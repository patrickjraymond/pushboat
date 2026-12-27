# The release file

For a project that builds its releases with its own script. The script writes one JSON file on this Mac, and the page shows the builds in it. Name the file in `release_file` in `settings.json`. A project that releases with a GitHub Actions workflow names it in `release_workflow` instead and needs no file.

```json
{
  "builds": [
    {
      "name": "1.4, build 212",
      "when": "2026-03-02T14:05:00-08:00",
      "words": "Packaging failed.",
      "steps": [
        {"name": "Unit tests", "result": "passed", "took_seconds": 180},
        {"name": "Package", "result": "failed", "took_seconds": 120, "note": "The signing certificate expired."},
        {"name": "Upload", "result": "waiting"}
      ]
    }
  ]
}
```

| Field | What it holds |
| --- | --- |
| `builds` | Newest first. The page shows the first 3. |
| `name` | What this build is called. Required. |
| `when` | When it started, as ISO 8601. Optional. |
| `words` | One sentence about where it stands. Optional. |
| `steps` | In the order they run, 30 at most. Required. |
| `steps[].name` | Required. |
| `steps[].result` | `passed`, `failed`, `running` or `waiting`. Required. |
| `steps[].took_seconds` | Optional. |
| `steps[].note` | Shown with the step, for what to do about a failure. Optional. |

The file is read every 2 minutes, up to 1 MB. Write it to a new file and rename it over the old one, so it is never read half written. The page has no button that runs a step of this file again.
