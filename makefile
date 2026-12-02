# This is dependent on "correct" Java and Python installations. Manually startting the server and clients is not too difficult, so hopefully that is fine.
# Added python3 support for systems where python3 is the usual
JAVA ?= java
JAVAC ?= javac
PYTHON ?= python
PYTHON3 ?= python3

.PHONY: all server run-cli run-gui clean gui cli server-python3 run-cli-python3 run-gui-python3 gui-python3 cli-python3 clean-python3

# Default to running the GUI and the server
all: run-gui

# In an attempt to make this cross-platform, Python is used to make the build directory and open the server as a process
server:
	$(PYTHON) -c "import os; os.makedirs('build', exist_ok=True)"
	$(JAVAC) -d build BulletinBoardServer.java
	$(PYTHON) -c "import subprocess, os; subprocess.Popen(['$(JAVA)', '-cp', 'build', 'BulletinBoardServer'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=(os.name != 'nt'), creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0))"
	$(PYTHON) -c "import time; time.sleep(2)"

server-python3:
	$(PYTHON3) -c "import os; os.makedirs('build', exist_ok=True)"
	$(JAVAC) -d build BulletinBoardServer.java
	$(PYTHON3) -c "import subprocess, os; subprocess.Popen(['$(JAVA)', '-cp', 'build', 'BulletinBoardServer'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=(os.name != 'nt'), creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0))"
	$(PYTHON3) -c "import time; time.sleep(2)"

# These four also open the server
run-cli: server
	$(PYTHON) httpclient.py

run-gui: server
	$(PYTHON) guiclient.py

run-cli-python3: server-python3
	$(PYTHON3) httpclient.py

run-gui-python3: server-python3
	$(PYTHON3) guiclient.py

# These just run the clients, which really isn't necessary, but why not?
gui:
	$(PYTHON) guiclient.py

cli:
	$(PYTHON) httpclient.py

gui-python3:
	$(PYTHON3) guiclient.py

cli-python3:
	$(PYTHON3) httpclient.py

# This removes the build directory to clean up after itself
clean:
	$(PYTHON) -c "import shutil; shutil.rmtree('build', ignore_errors=True)"

clean-python3:
	$(PYTHON3) -c "import shutil; shutil.rmtree('build', ignore_errors=True)"