# The release firmware: only what the app needs, and a _boot.py that leaves the board's own
# storage alone. firmware/build.sh adds seedsigner_release.py, the settings it was built with.
module("machine.py", base_path="$(PORT_DIR)/modules")
module("_boot.py", base_path="release")
module("main.py", base_path="release")
include("manifest_app.py")
