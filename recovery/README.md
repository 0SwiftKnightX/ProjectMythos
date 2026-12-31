# Source-only recovery subtree

The Git subtree intentionally excludes the uploaded APK, decoded artwork, full native outputs, generated scenes, build tools and executable artifacts. The private Library recovery bundle preserves those files and the same relative workspace layout.

From this subtree, put the already supplied APK in `input/quirk-0-15-11645.apk` and run `python3 integration/run_pipeline.py`. Standard host requirements and exact scope are in `integration/README.md`. No original game music or assets are fetched from third-party sources.

`integration/verification/build-summary.json` records the local end-to-end inspection build. It does not certify full gameplay, VR parity, physical Android testing or Windows runtime testing. The Linux process started successfully; packet tracing was blocked by the execution environment and is explicitly recorded that way.
