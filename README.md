![logo.png](docs/images/logo.png)

[![Supported Python Version](https://img.shields.io/badge/python-3.12-blue)]()
[![Windows](https://github.com/TheMariday/MariMapper/actions/workflows/test_windows.yml/badge.svg)](https://github.com/TheMariday/MariMapper/actions/workflows/test_windows.yml)
[![Ubuntu](https://github.com/TheMariday/MariMapper/actions/workflows/test_ubuntu.yml/badge.svg)](https://github.com/TheMariday/MariMapper/actions/workflows/test_ubuntu.yml)
[![MacOS](https://github.com/TheMariday/MariMapper/actions/workflows/test_mac.yml/badge.svg)](https://github.com/TheMariday/MariMapper/actions/workflows/test_mac.yml)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

> [!WARNING]  
> Marimapper is currently undergoing major breaking changes
> 
> v4.0.0 is targetted for release in November 2026
>
> See more info [here](https://github.com/TheMariday/marimapper/discussions/86)

### Marimapper can use your webcam to map addressable LEDs to 3D space!

![](docs/images/reconstruct_with_normals_and_strips.png)

Above example data folder can be found under [docs/highbeam_example/](docs/highbeam_example)

> [!CAUTION]
> Exposure control is [not supported on mac](https://github.com/TheMariday/marimapper/issues/51)
> 
> You can however adjust the exposure manually in third party tools or use the software that comes with your webcam


## Step 0: Install

If you're on Windows, first install UV with

`powershell -c "irm https://astral.sh/uv/install.ps1 | iex"` 

Or if you're using Linux or Mac

`curl -LsSf https://astral.sh/uv/install.sh | sh`

Once UV is installed, install marimapper with

`uv tool install --python 3.12 git+https://github.com/TheMariday/marimapper`

You can run the scripts anywhere by just typing them into a console.


If you don't want to use UV, then Marimapper also supports PipX and pip

## Step 1: Test your camera

> [!TIP]
> use `--help` for any MariMapper command to show a full list of additional arguments! 
> 
> Some not even in this doc...

Run `marimapper_check_camera` to ensure your camera is compatible with MariMapper, or check the list below:

- HP 4310 (settings may not revert)
- Logitech C920
- Dell Latitude 5521 built-in
- HP Envy x360 built-in 

If your camera works, please drop me a line, so I can add it to the list!


Test LED identification by turning down the lights and holding a torch or led up to the camera.

This should start with few warnings, no errors and produce a **very** dark image
with a single crosshair on centered on your LED.

Wrong webcam? MariMapper tools use `--device 0` by default, use `--device 1` to switch to your second webcam.

#### Using a network video stream

`--device` also takes the URL of a network video stream (`http://`, `https://`, `rtsp://` or `rtmp://`), so you can use an IP camera or a phone running a camera streaming app. If the URL plays in a web browser or VLC, MariMapper should be able to use it:

`marimapper_check_camera --device http://192.168.1.20:8080/video`

For example, the Android [DroidCam](https://www.dev47apps.com/) app streams at `http://<phone ip>:4747/video`.

> [!NOTE]
> MariMapper can't change the exposure of a network stream, so `--exposure` has no effect. Dim the room and use the camera's or app's own settings to darken the image.

![alt text](docs/images/camera_check.png "Camera Check window")


> [!TIP]
> If the image is still too bright or you can't see a crosshair on your LED, try dimming the lights and playing around with:
> 
> - `--exposure` - The lower the darker, defaults to `-10`, my webcam only goes down to `-11`
> - `--threshold` - The lower the more detections, ranges between `0-255`,  defaults to `128`
## Step 2: Choose your backend

For the Marimapper to communicate with your leds, it requires a backend.

Please see below for documentation on how to run the following backends:

- 🟢 [FadeCandy](https://github.com/TheMariday/marimapper/tree/main/docs/backends/FadeCandy.md) - Tested
- 🟢 [FCMega](https://github.com/TheMariday/marimapper/tree/main/docs/backends/FCMEGA.md) - Tested
- 🟠 [WLED](https://github.com/TheMariday/marimapper/tree/main/docs/backends/WLED.md) - Community tested
- 🟠 [PixelBlaze](https://github.com/TheMariday/marimapper/tree/main/docs/backends/PixelBlaze.md) - Community tested
- 🔴 [ArtNet](https://github.com/TheMariday/marimapper/tree/main/docs/backends/ArtNet.md) - Experimental

If your LED backend isn't supported, you need to write your own, 
[it's super simple](https://github.com/TheMariday/marimapper/tree/main/docs/backends/custom.md)!


> [!TIP]
> use `marimapper wled --help` for any backend to show a full list of additional arguments 
> such as server, channel, etc! 
> 
> Some not even in this doc...

> [!TIP]
> Several WLED devices can be scanned as one string: give `--server` a comma separated list, e.g.
> `marimapper wled --server 192.168.1.50,192.168.1.51,192.168.1.52`. The LED numbers carry on from one
> device to the next in the order they are listed, so the whole object comes out as one 3D map. Keep the
> same order for every scan of it.

## Step 3: Setup your scene

- 🪨 Make sure that your camera is stable and won't move, try mounting it on a tripod if you can
- 💡 Make sure there are no light sources in your cameras view, tape up power leds and notification lights
- ✋ Make sure you can move your camera around without changing the layout of your leds, 
even a small nudge can throw off the reconstructor!

## Step 4: [It's time to thunderize!](https://youtu.be/-5KJiHc3Nuc?t=121)

In a new folder, run `marimapper fadecandy`

and change `fadecandy` to whatever backend you're using and use `--help` to show more options

Set up your LEDs so most of them are in view and when you're ready, type `y` when prompted with `Start scan? [y/n]`

This will turn each LED on and off in turn, **do not move the camera or leds during capture!**

If you just want a 2D map, this is where you can stop!

Rotate your leds or move your webcam to a new position

> [!TIP]
> As long as some of your leds are mostly in view, you can move your webcam to wherever you like!
> Try and get at least 3 views between 6° - 20° apart

#### Using several cameras at once

Instead of moving one camera, you can set up several and capture every LED from all of them in a single scan. Give `--device` a comma separated list:

`marimapper fadecandy --device 1,2`

Each LED is switched on once and looked for in every camera, so a scan with two cameras gives you two views for the price of one. Each camera counts as its own view, numbered in the order you list them, and they all feed the same reconstruction. Network streams can be mixed in too, e.g. `--device 1,http://192.168.1.20:8080/video`.

`marimapper_check_camera --device 1,2` opens one window per camera so you can check them all.

> [!NOTE]
> - The cameras must not move during a scan, just like a single camera. A camera that moved is dropped from that scan and the others are kept.
> - The reconstruction assumes every view comes from the same kind of camera (same lens and field of view), so use identical cameras.
> - An LED that one camera can't see is simply left out of that camera's view.
> - Several cameras share USB bandwidth, so plug them into different USB ports (or controllers) if you see dropped frames.

#### Capture first, reconstruct later

While you scan, MariMapper shows a line for the whole scan and a line for every camera, with how many LEDs each camera has detected and where it has gaps (runs of LEDs it missed between two it saw). Short gaps are marked `fillable` because the reconstruction interpolates them, longer ones are `too long` and are listed when the scan finishes.

If you only want to collect data for now, add `--capture_only` to skip the live 3D reconstruction and the 3D window:

`marimapper wled --server 192.168.1.50 --capture_only`

Build the 3D map from the saved scans whenever you like with `marimapper_reconstruct` (use `--dir` if your scans are in another folder):

`marimapper_reconstruct`

#### Scanning only some of the LEDs

`--start` and `--end` scan one range. To scan several, e.g. the parts of a long string that a camera position can
see, use `--range` (each range includes both ends):

`marimapper wled --server 192.168.1.50 --range 300-500,1600-1900`

All the ranges form one scan, so each camera still gives one view and the reconstruction can tie them together.

Once there is a 3D map, an area can be rescanned by where it is instead of by LED numbers: `--near 42` scans every
LED within `--radius` (default 10, about LED spacings) of LED 42 in the `led_map_3d.csv` in `--dir`, plus the
unmapped LEDs next to them. Several centres (`--near 42,1700`) and `--range` can be combined; the LEDs picked are
printed before the scan, and the preview lights only those.
The 3D view shows LED numbers (every 10th in yellow, the LEDs either side of a gap in red) to help pick the ranges
for a rescan.

#### Windows, lamps and other lights

Before each LED goes on, every camera takes a picture, and only light that is new since then counts as the LED.
A window, a lamp or a power LED in view is in both pictures and is ignored, even when daylight slowly changes.
`--no_background_subtraction` goes back to looking at the whole picture.

#### Placing the cameras

Between scans, while MariMapper waits for you to start one, it lights a random handful of LEDs and changes them every second. Every camera window circles the spots it finds (with the same `--threshold` the scan uses) and shows what share of the lit LEDs that camera sees, so you can move the cameras until they see as many as possible before the scan. Only the LEDs being scanned (`--start` to `--end`, or `--range`) are lit. It needs a backend that can set many LEDs at once (WLED can); `--no_preview` turns it off.

> [!NOTE]
> Options can be given before or after the backend name: `marimapper wled --device 1,2` and `marimapper --device 1,2 wled` do the same.
Once you have a few views and the reconstructor succeeds, a new window will appear showing the reconstructed 3D positions of your LEDs.

If the window doesn't appear after 4 scans, then something has gone horribly wrong. Delete the scan .csv files in the current working directory and try again.

If it doesn't look quite right, add some more scans!

Here is an example reconstruction of a test tube of LEDs I have

![](docs/images/live_example.png)


### How to move the model around

- Click and drag to rotate the model around. 
- Hold shift to roll the camera
- Use the scroll wheel to zoom in / out
- Use the `n` key to hide / show normals
- Use the `+` / `-` keys to increase / decrease point sizes
- Use `1`, `2`, `3` & `4` keys to change colour scheme

### LED Colors:
By default (`1`), the colors of the leds in the visualiser are as follows:

- Green: Reconstructed
- Blue: Interpolated

# Not working?

Make sure you've read this readme all the way through and do give those error messages a good read too.

They should be able to tell you at least roughly what area is going wrong.

If you want a lot more reading material, run `marimapper` with `-v` to put it into verbose mode.
This will tell you pretty much everything marimapper is doing under the hood.
Also good if you're just curious as to why *x* is taking so long!

# Feedback

I would really love to hear what you think and if you have any bugs or improvements, please raise them here or drop me a
line on [Telegram](https://t.me/themariday).

You can also raise issues [on this repo's issues page](https://github.com/TheMariday/marimapper/issues)

If you implement a backend that you think others might use, 
please raise a [pull request](https://github.com/TheMariday/marimapper/pulls) 
or just drop me a message on [Telegram](https://t.me/themariday)!

You can find a guide on how to write backends [here](marimapper\backends\backend_writing_guide.md)

# Licensing

The licensing on this is [GPLv3](LICENSE).

The TLDR is you can do anything you like with this as long as it's open source
