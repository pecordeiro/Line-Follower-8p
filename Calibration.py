#!/usr/bin/python3
"""
Solis Robot - SoBot

Calibration.py: Calibration of the Yahboom 8-LP line sensor for Line_Sensor_8p.py.
                Only reads the sensor, the robot does not move.

Created By   : <name>
Version      : 1.0

Company: Solis Tecnologia
"""

from time import sleep, strftime
import serial
import serial.tools.list_ports
import json

SAMPLES = 20                # Modify - Number of frames for each average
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

sensor.write(b"$0,1,0#")            # Starts analog mode of the line sensor
sleep(1)


# Reads the line sensor and returns the average of each sensor
def read_average(samples):
    total = [0] * 8
    count = 0
    tries = 0

    sensor.reset_input_buffer()             # Discard old frames
    sensor.read_until(b"#")                 # Discard incomplete frame

    while count < samples:
        tries += 1
        if(tries > samples * 10):
            print("Sem dados do sensor. Verifique a porta e a ligação TX/RX.")
            sensor.write(b"$0,0,0#")
            exit()

        data_line = sensor.read_until(b"#").decode("ascii", "ignore")   # Read data

        #'$A,x1:221,x2:246,x3:246,x4:244,x5:264,x6:252,x7:242,x8:227#'

        start = data_line.find("$A,")
        if((start == -1) or (not data_line.endswith("#"))):
            continue                        # Incomplete frame, read again

        try:
            values = [int(item.split(":")[1]) for item in data_line[start+3:-1].split(",")]
        except (ValueError, IndexError):
            continue
        if(len(values) != 8):
            continue

        for i in range(8):
            total[i] += values[i]
        count += 1

    return [round(value / samples) for value in total]


print("Calibração do sensor de linha 8-LP (o robô não se movimenta)")
print("A carenagem deve estar montada, na altura de trabalho.")

OUTER = (0, 1, 2, 5, 6, 7)          # x1, x2, x3, x6, x7, x8
black = [None] * 8                  # x4 and x5 only use the leaving value
threshold = [None] * 8

# Step 1 - White
input("\n1/9 - Coloque todos os sensores sobre o BRANCO e pressione Enter")
white = read_average(SAMPLES)
print(f"Branco: {white}")

# Steps 2 to 7 - Black of each outer sensor, one by one
step = 2
for i in OUTER:
    input(f"\n{step}/9 - Coloque a linha preta somente embaixo de x{i+1} e pressione Enter")
    black[i] = read_average(SAMPLES)[i]
    print(f"x{i+1} preto: {black[i]}")
    step += 1

# Step 8 - Where the correction must start, leaving to the left (x4 losing the line)
input("\n8/9 - Coloque onde deve começar a correção (Borda), saindo para a ESQUERDA (x4 perdendo a linha), e pressione Enter")
leaving_left = read_average(SAMPLES)
print(f"x4 saindo: {leaving_left[3]}")

# Step 9 - Where the correction must start, leaving to the right (x5 losing the line)
input("\n9/9 - Coloque onde deve começar a correção (Borda), saindo para a DIREITA (x5 perdendo a linha), e pressione Enter")
leaving_right = read_average(SAMPLES)
print(f"x5 saindo: {leaving_right[4]}")

sensor.write(b"$0,0,0#")            # Stops the line sensor
sensor.close()

# Black/white limit of each outer sensor (middle between white and black)
for i in OUTER:
    threshold[i] = round((white[i] + black[i]) / 2)

# Check the values
for i in OUTER:
    if(black[i] - white[i] < 600):
        print(f"AVISO: x{i+1} com pouca diferença entre branco e preto ({black[i] - white[i]}).")

if(leaving_left[3] <= white[3]):
    print("AVISO: valor de x4 saindo igual ao branco. Repita o passo 8 com a linha ainda sob x4.")

if(leaving_right[4] <= white[4]):
    print("AVISO: valor de x5 saindo igual ao branco. Repita o passo 9 com a linha ainda sob x5.")

# Save calibration of this robot
calibration = {
    "date": strftime("%Y-%m-%d %H:%M:%S"),
    "white": white,
    "black": black,
    "threshold": threshold,
    "leaving_x4": leaving_left[3],
    "leaving_x5": leaving_right[4]
}

with open(CALIBRATION_FILE, "w") as file:
    json.dump(calibration, file, indent=2)

print(f"\nLimiar: {threshold}")
print(f"Calibração salva em {CALIBRATION_FILE}")
