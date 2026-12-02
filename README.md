Gavin King / Nate Barnhart / Nicholas Durbin

## How to Run
Our project is divided between the server, implemented as `BulletinBoardServer.java`, and the client, implemented as `httpclient.py`

As the GUI implementation is extra credit, that has been implemented as its own file in `guiclient.py`
This uses `tkinter`, which is typically already installed alongside Python; please install it if it is not installed

To test our project, first compile and run `BulletinBoardServer.java`
Then, in another terminal, run either `httpclient.py` or  `guiclient.py`
The two clients are interoperable, and can be tested in multiple instances with any combination of the two

Alternatively, the makefile can allow for a simple run, assuming proper Java/Python installations

On systems where the command to run a Python script would be `python`, run `make` to start the server and a GUI, `make run-cli` for a server and a CLI, or `make gui` or `make cli` to only run another instance of the GUI/CLI

On systems where the command to run a Python script would be `python3`, run `make run-gui-python3` to start a server and a GUI, `make run-cli-python3` for a server and a CLI, or `make gui-python3` or `make cli-python3` to only run another instance of the GUI/CLI

`make clean` or `make clean-python3` should remove the build directory once everything is compiled

The makefile was written with the intent of allowing multiple system configurations to easily run the project, but if it does not work properly on your system, please run the server and client(s) separately using a terminal or other standard method

## CLI Usage Instructions
Commands should generally follow the criteria found in Project 2 specification document

For specific guidance regarding syntax, type the `help` command after running

## GUI Usage Instructions
The GUI is meant to be user-friendly and easy to operate

Before sending or reading any messages, first type in a username at the top, and press connect

On the left, you can join or leave selected boards, as well as see what users are in your active board

On the right, you can select your active board, enter a message ID (or double-click a message) to print its contents in server activity, and post messages

At the bottom, you can see server activity and messages as they come

## Note
`SERVER_ARCHITECTURE.md` is an additional documentation file going over the server architecture in-depth
