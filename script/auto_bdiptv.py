name: Update BDIPTV Playlist

on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:

permissions:
  contents: write

jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Run once and update playlist
        run: |
          python -c "import auto_bdiptv; auto_bdiptv.build_playlist()"
      - name: Commit and push changes
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add bdiptv_playlist.m3u
          git diff --staged --quiet || git commit -m "Update BDIPTV tokens"
          git push
