COIN OPERATED 1.1, the controller input files, with an emulator for the command line

EMULATOR ONLY: it runs in the changed ares v148 in this folder. No other emulator is known to run it,
and it has never run on a real Nintendo 64.
FOUR CONTROLLERS: the input files use all four controller ports. The emulator does that part by
itself, you play with controller 1.

To just play it on Windows, sm64-doom-win has a program with a menu. You need Super Mario 64, US
version, as an unmodified .z64 (SHA-1 9bef1128717f958171a4afac3ed78ee2bb4e86ce). It is not included.

  play.exe          the changed ares v148 with a window. play.exe --help lists the options
  n64.dll           the emulator itself
  episodes          the finished input files, one for each episode, in two forms
  DEVICE.md         the format of the input files, and the data device in port 2
  make-input.bat    only if you want to: makes input files from your own DOOM.WAD


1. PLAY
     play.exe "C:\path\Super Mario 64 (US).z64" episodes\episode-1.n64replay --upscale 2
     play.exe "C:\path\Super Mario 64 (US).z64" episodes\episode-1.m64 --upscale 2

   Both begin at power-on. Controller 1 is yours from the title on.
     .n64replay   the start on four controllers, then a data device in port 2
     .m64         ordinary controller replies on all four ports, as a Mupen64 movie
   --save-state start.state keeps the moment before the title, --state start.state begins there.

2. DOOM'S OWN LEVELS, if you have the first DOOM
     make-input.bat "C:\path\Super Mario 64 (US).z64" "C:\path\DOOM.WAD"

   makes input\coin-operated.n64replay and .m64 with all 36 levels. Do not pass these two on: the
   levels and songs of your WAD are inside.

The .m64 does not work in Mupen64, which does not imitate the sound chip closely enough for the
bug at the beginning. Neither file has been tried on a real console, and the data device exists
only in this emulator.

The way to the bug contains tool-assisted input by others, from TASVideos publication 3264M. They
are named in licenses\CREDITS.md. If you show a video of the start, please keep that credit.

The episodes come from Freedoom 0.13.0 (freedoom.github.io). Its licence and its many authors are
in licenses\Freedoom. If you pass an episode on, these have to go along.

Our own code is under the MIT licence (LICENSE.txt). The other parts have theirs in "licenses".
