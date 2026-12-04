# Solis Robot - SoBot
![SoBot]([imgs/1796404217264_image.png](https://github.com/pecordeiro/Line-Follower-8p/blob/main/imgs/SOBOT_LS8LP.png?raw=true))
# Introduction

AMR (autonomous mobile robotics) platform equipped with a camera system, ultrasonic and photoelectric sensors, works with a high rate of precision and repeatability of its movements, as it uses stepper motors in its movement and navigation, the SoBot also can be termed as a research and development interface, as it facilitates the practical experimentation of algorithms from the simplest to the most complex level.

This product was developed 100% by Solis Tecnologia, and has a lot of technology employing cutting-edge concepts, such as:

The motors can be controlled simultaneously or individually.
The user can select different accessories to implement to the robot.
Several programming languages can be used to connect via API.

# Components

* Main structure in aluminum
* Robot Control Driver
* Raspberry Pi 4B board <img align="center" height="30" width="40" src="https://github.com/devicons/devicon/blob/master/icons/raspberrypi/raspberrypi-original.svg">
* 2x NEMA-23 Stepper Motors
* 2x 12V/5A battery
* Line sensor Yahboom 8-LP (8 channels)
* USB-serial adapter CP2102


# Programming Example
## [LINE SENSOR 8P.py](Line_Sensor_8p.py)
This code makes the SoBot follow a black line using the Yahboom 8-LP line sensor in analog mode over UART. The calibration of each robot is read from a JSON file created by the calibration program. The two middle sensors (x4 and x5) decide the movement: forward when the line is between them, a correction to the right or to the left when one of them starts to leave the line, and backward when both lose the line. The robot stops after losing the line 5 times in a row.

### Programming Language

* Python <img align="center" height="30" width="40" src="https://raw.githubusercontent.com/devicons/devicon/master/icons/python/python-original.svg">

### ⚠️ Important

We recommend **avoiding general library updates** (`pip install --upgrade`).

**Why?**  
Some libraries (e.g. NumPy) introduce significant changes between versions that can break code that was previously working perfectly.

### ✅ Recommended Best Practice:

- Update **libraries individually**, one at a time:
  ```bash
  pip install pyserial==3.5   # example of a stable version
  ```

### Required Libraries

~~~python
from time import sleep
import serial
import serial.tools.list_ports
import json
import os
~~~

The ''time'' library is needed to generate time delays, the ''serial'' library for serial/usb Raspberry connection with the robot controller driver and with the line sensor, and the ''json'' and ''os'' libraries to read the calibration file.

### Code Description
```
📂Line-Follower-8p
     📂 imgs                   →  Images for the repo.
     📘 Line_Sensor_8p.py      →  Main Code ✅
     📘 Calibration.py         →  Calibration of the line sensor.
     📘 interface.py           →  Interface to study the line sensor.
```
The programs search the serial ports by name, so they keep working when the port number changes (/dev/ttyUSB0, /dev/ttyUSB1...). The robot control driver is found as **VCOM** (57600 baud) and the line sensor adapter as **CP2102** (115200 baud).

**Line_Sensor_8p.py:** Configures the serial communication and the movement parameters, reads the calibration file and follows the line. Each movement command is sent only once, when the state changes (flags), followed by a short delay.

**Calibration.py:** Calibrates the line sensor of the robot in 9 steps (the robot does not move) and saves the file calibration.json. Each robot has its own file, because the height of the sensor changes between robots.

**interface.py:** Graphic interface (tkinter) to study the line sensor: the 8 channels in real time (analog and digital), the estimated line position, the analog history, CSV recording and the raw serial data. It also has a simulator to test without the sensor.

![](imgs/interface.png)

### How to Use

1. Run the calibration once for each robot and follow the steps on the terminal:
   ```bash
   python3 Calibration.py
   ```
2. Put the robot on the line and run the line follower (Ctrl+C to stop):
   ```bash
   python3 Line_Sensor_8p.py
   ```
3. To study the sensor (needs a screen, or VNC):
   ```bash
   python3 interface.py
   ```

The path of the calibration file is set in both programs (`CALIBRATION_FILE`, marked with `# Modify`).


# Concepts

### Line Sensor
The module has 8 infrared emitter/receiver pairs, from x1 (left) to x8 (right). The white surface reflects the light and the black surface absorbs it. Over UART (115200 baud, 8N1) the module only sends data after receiving a command:

| Command | Effect |
|---|---|
| `$0,0,1#` | Sends digital |
| `$0,1,0#` | Sends analog |
| `$0,1,1#` | Sends analog and digital |
| `$0,0,0#` | Stops sending |
| `$1,0,0#` | Enters the calibration mode of the module |

Answers: `$D,x1:0,...,x8:0#` and `$A,x1:4096,...,x8:4096#`. On the real sensor the black line is a **high** analog value (~2900 to 3500) and the white floor a **low** value (~220 to 265). The channels are not equal, so the calibration is done for each sensor.

### Calibration
| Step | Robot position | Saved value |
|---|---|---|
| 1 | All sensors on white | white of the 8 sensors |
| 2 to 7 | Black line under one sensor at a time: x1, x2, x3, x6, x7, x8 | black of that sensor |
| 8 | Where the correction must start (edge), leaving to the left (x4 losing the line) | leaving_x4 |
| 9 | Where the correction must start (edge), leaving to the right (x5 losing the line) | leaving_x5 |

* The black is read one sensor at a time because, with all sensors on black, the light of the neighbors increases the value.
* x4 and x5 only have the leaving value: when following, the line stays between them.
* Steps 8 and 9 set **when the correction starts**. The robot does not need to be exactly on the edge: put it where the correction must start. The further inside the line steps 8 and 9 are calibrated, the earlier the correction starts and the more the robot corrects. Calibrated on the edge, it only corrects when the sensor is almost out of the line.
* The threshold of the outer sensors is the middle point between white and black.
* Warnings: difference between white and black lower than 600, or leaving value equal to white. In these cases, repeat the step.

### Line Following
The limits are the values of steps 8 and 9 of the calibration: `limit_x4 = leaving_x4` and `limit_x5 = leaving_x5`. Below the limit, the sensor is leaving the line and the correction starts.

| x4 | x5 | Command | LED | Meaning |
|---|---|---|---|---|
| ≥ limit | ≥ limit | MT0 MF | Green | Line centered: forward |
| < limit | ≥ limit | MT0 MR | Green/blue | Robot leaving to the left: turn right |
| ≥ limit | < limit | MT0 ML | Blue | Robot leaving to the right: turn left |
| < limit | < limit | MT0 MB | Red | Line lost: backward |

* The control driver keeps executing the last command until it receives another one.
* On backward, all flags are reset, so as soon as x4 or x5 see the line again the robot leaves the backward movement.

### Continuous Movement Commands
| Part | Meaning |
|---|---|
| MT0 | Wheel motors |
| MC | Continuous mode settings |
| MD1 / MD0 | Curve type: MD1 differential (arc), MD0 on its own axis |
| RI | Inner wheel radius of the differential curve, 10 to 9999 mm |
| AT / DT | Acceleration / deceleration time in ms |
| V | Cruise speed in cm/s (0 to 25) |
| MT0 ME1 / MT0 ME0 | Enables / disables the motors in continuous mode |
| MF MB ML MR MP | Forward, backward, left, right, pause |

Settings of this example: `MT0 MC MD1 RI10 AT100 DT100 V5`.

### Curve Concepts
With MD1 every correction is the same curve, set by RI. The curve of the map has its own radius, so in the curves the robot alternates forward and correction.

* Robot curve more open than the map curve: the line slips out of x4 and x5 and the robot goes backward.
* Robot curve more closed than the map curve: the correction is stronger, but the line is not lost.
* Rule: the robot curve must be a little more closed than the most closed part of the map. Erring to the inside is better than to the outside.

| Parameter | Higher | Lower |
|---|---|---|
| RI (how much it corrects) | Open curve, soft correction. Can lose the line in closed curves. | Closed curve, strong correction. Follows closed curves. |
| V | The line leaves the center before the correction takes effect. | More time to correct; slower. |

RI is the radius of the inner wheel, not of the robot center:

~~~
RI = map curve radius - (distance between wheels / 2)
~~~

Use about 20 to 30% less, so the robot curve is a little more closed than the map. If the map curve is irregular (made with tape), find the RI by testing: lower it until the robot follows the whole curve. If even a low RI does not follow, MD0 (turn on its own axis) is the alternative.


### Flowchart

**Line_Sensor_8p.py**

![](imgs/Flowchart_Line_Sensor_8p.png)

**Calibration.py**

![](imgs/Flowchart_Calibration.png)

# Reference Link
[SolisTecnologia website](https://www.solistecnologia.com.br/sobot)

# Please Contact Us
If you have any problem when using our robot after checking this tutorial, please contact us.

### Phone:
+55 1143040786

### Technical support email: 
contato@solistecnologia.com.br


![](imgs/logo.png)
