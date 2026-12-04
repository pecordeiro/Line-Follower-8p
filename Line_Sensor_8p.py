#!/usr/bin/python3
"""
Solis Robot - SoBot

Line_Sensor_8p.py: Programming example for the Solis robot to follow a line
                   using the Yahboom 8-LP analog line sensor.

Based on     : Line_Sensor.py (Vinicius M. Kawakami and Rodrigo L. de Carvalho)
Created By   : <name>
Version      : 1.0

Company: Solis Tecnologia
"""

from time import sleep
import serial
import serial.tools.list_ports
import json
import os


flag_forward = 0
flag_left = 0
flag_right = 0
flag_enable = 1
count_bl = 0

TOLERANCE = 100            # Modify - Starts the correction before reaching the leaving value

CALIBRATION_FILE = "/home/pi/Line-Follower-8p/calibration.json"    # Modify


def serial_device_finder (name_device):
    # List all available serial ports
    ports = serial.tools.list_ports.comports()

    for port in ports:
        # Check if the port description contains the device name
        if name_device in port.description:
            print(f"Device found: {port.device} - {port.description}")
            return port.device

    # If can't find the device
    print(f"Device '{name_device}' not found.")
    return None


if __name__ == '__main__':

    Desc_SoBot_serial = "VCOM"

    # Serial connection of the SoBot power and control board
    usb = serial.Serial()
    serial_SoBot = serial_device_finder(Desc_SoBot_serial)

    if serial_SoBot :
        # Connect to the found device
        usb = serial.Serial(serial_SoBot, baudrate=57600, timeout=1, dsrdtr=False)
        usb.flush()
        print(f"Connected to device: {serial_SoBot}")
    else:
        print("No device 0 was connected.")

    Desc_Sensor_serial = "CP2102"

    # Serial connection of the line sensor (8-LP)
    sensor = serial.Serial()
    serial_Sensor = serial_device_finder(Desc_Sensor_serial)

    if serial_Sensor :
        # Connect to the found device
        sensor = serial.Serial(serial_Sensor, baudrate=115200, timeout=0.1)
        print(f"Connected to device: {serial_Sensor}")
    else:
        print("No line sensor was connected.")

    # Load calibration of this robot (created by Calibration.py)
    if(not os.path.exists(CALIBRATION_FILE)):
        print("Calibration file not found. Run Calibration.py first.")
        exit()

    with open(CALIBRATION_FILE) as file:
        calibration = json.load(file)

    threshold = calibration["threshold"]                        # Black/white limit of x1..x8
    limit_x4 = calibration["leaving_x4"] + TOLERANCE            # x4 below this = leaving to the left
    limit_x5 = calibration["leaving_x5"] + TOLERANCE            # x5 below this = leaving to the right

    sensor.write(b"$0,1,0#")            # Starts analog mode of the line sensor

    usb.write(b"LT E1 RD0 GR50 BL0")    # Turn on led tape in green

    sleep(2)
    usb.write(b"MT0 MC MD1 RI10 AT100 DT100 V5") # Parameter settings for continuous mode
    sleep(1)
    usb.write(b"MT0 ME1")               # Enables wheel motors on mode continuous
    sleep(1)

    try:
        while flag_enable == 1:

            sensor.reset_input_buffer()             # Discard old frames
            sensor.read_until(b"#")                 # Discard incomplete frame
            data_line = sensor.read_until(b"#").decode("ascii", "ignore")   # Read data

            #'$A,x1:221,x2:246,x3:246,x4:244,x5:264,x6:252,x7:242,x8:227#'

            start = data_line.find("$A,")
            if((start == -1) or (not data_line.endswith("#"))):
                continue                            # Incomplete frame, read again

            try:
                values = [int(item.split(":")[1]) for item in data_line[start+3:-1].split(",")]
            except (ValueError, IndexError):
                continue
            if(len(values) != 8):
                continue

            x4 = values[3]
            x5 = values[4]

            # Outer sensors as line yes/no (for curves and marks, used later)
            line_outer = [values[i] > threshold[i] for i in (0, 1, 2, 5, 6, 7)]

            print(f"x4: {x4} - x5: {x5} - Outer: {line_outer}")

            # Check if line is centered between x4 and x5
            if((x4 >= limit_x4) and (x5 >= limit_x5)):
                if(flag_forward == 0):
                    flag_forward = 1
                    flag_left = 0
                    flag_right = 0
                    count_bl = 0
                    usb.write(b"LT E1 RD0 GR50 BL0")
                    usb.write(b"MT0 MF")        # Moving to forward
                    sleep(0.1)

            # Check if x4 is leaving the line (robot leaving to the left)
            elif((x4 < limit_x4) and (x5 >= limit_x5)):
                if(flag_right == 0):
                    flag_forward = 0
                    flag_left = 0
                    flag_right = 1
                    count_bl = 0
                    usb.write(b"MT0 MR")        # Turn right
                    usb.write(b"LT E1 RD0 GR15 BL25")
                    sleep(0.1)

            # Check if x5 is leaving the line (robot leaving to the right)
            elif((x5 < limit_x5) and (x4 >= limit_x4)):
                if(flag_left == 0):
                    flag_forward = 0
                    flag_left = 1
                    flag_right = 0
                    count_bl = 0
                    usb.write(b"MT0 ML")        # Turn left
                    usb.write(b"LT E1 RD0 GR0 BL50")
                    sleep(0.1)

            # Check if x4 and x5 lost the line
            else:
                flag_forward = 0
                flag_left = 0
                flag_right = 0
                count_bl += 1
                usb.write(b"LT E1 RD50 GR0 BL0")
                usb.write(b"MT0 MB")        # Moving to back
                sleep(0.1)

                if(count_bl >= 5):
                    flag_enable = 0

    except KeyboardInterrupt:
        print("Stopped by user")


    sensor.write(b"$0,0,0#")            # Stops the line sensor
    usb.write(b"MT0 MP")                # Moviment Pause
    sleep(0.5)
    usb.write(b"MT0 ME0")               # Disables wheel motors on mode continuous
    usb.write(b"LT E1 RD0 GR0 BL0")
    sleep(0.5)
    usb.write(b"LT E1 RD50 GR0 BL0")
    sleep(0.5)
    usb.write(b"LT E1 RD0 GR0 BL0")
    sleep(0.5)
    usb.write(b"LT E1 RD50 GR0 BL0")
    sleep(0.5)
    usb.write(b"LT E1 RD0 GR0 BL0")
    sleep(0.5)
    usb.write(b"LT E1 RD50 GR0 BL0")
    sleep(0.5)
    usb.write(b"LT E1 RD0 GR0 BL0")
    usb.write(b"LT E0")
