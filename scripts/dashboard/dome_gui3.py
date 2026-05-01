import json
import math
import socket
import tkinter as tk
from datetime import UTC, datetime
from io import BytesIO
from tkinter import messagebox, ttk

import PIL
import requests
from PIL import Image, ImageTk


class RotatingRectangleApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Swope Status")
        # Configure grid weights to prevent resizing based on content
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        self.dome_lights = tk.BooleanVar()
        self.angle = 0  # Initialize angle
        self.point = None  # Initialize point

        # Create frames for quadrants
        self.upper_left_frame = tk.Frame(
            self.root, width=250, height=230, bd=2, relief="raised"
        )
        self.upper_left_frame.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        self.upper_left_frame.grid_propagate(False)
        self.upper_right_frame = tk.Frame(
            self.root, width=580, height=230, bd=2, relief="raised"
        )
        self.upper_right_frame.grid(
            row=0, column=1, columnspan=2, padx=5, pady=5, sticky="nsew"
        )
        self.upper_right_frame.grid_propagate(False)

        self.lower_left_frame = tk.Frame(
            self.root, width=200, height=200, bd=2, relief="raised"
        )
        self.lower_left_frame.grid(row=1, column=0, padx=5, pady=5, sticky="nsew")
        self.lower_left_frame.grid_propagate(False)

        self.lower_right_frame = tk.Frame(
            self.root, width=200, height=200, bd=2, relief="raised"
        )
        self.lower_right_frame.grid(row=1, column=1, padx=5, pady=5, sticky="nsew")
        self.lower_right_frame.grid_propagate(False)

        self.lower_right_frame2 = tk.Frame(
            self.root, width=200, height=200, bd=2, relief="raised"
        )
        self.lower_right_frame2.grid(row=1, column=2, padx=5, pady=5, sticky="nsew")

        self.lower_right_frame2.grid_propagate(False)

        ## create additional frame upper right
        self.upper_right_frame2 = tk.Frame(
            self.root, width=180, height=200, bd=2, relief="raised"
        )
        self.upper_right_frame2.grid(
            row=0, column=3, rowspan=2, padx=5, pady=5, sticky="nsew"
        )
        self.upper_right_frame2.grid_propagate(False)

        # Create the canvas for drawing in the lower left quadrant
        self.canvas = tk.Canvas(self.lower_left_frame, width=200, height=200)
        self.canvas.pack()

        # Create labels for displaying values in the upper right quadrant
        self.ra_label = tk.Label(self.upper_right_frame, text="RA")
        self.ra_label.grid(row=0, column=0, sticky="w")
        self.ra_value = tk.Label(self.upper_right_frame, text="", fg="green")
        self.ra_value.grid(row=0, column=1, sticky="w")

        self.dec_label = tk.Label(self.upper_right_frame, text=" DEC")
        self.dec_label.grid(row=0, column=3, sticky="e")
        self.dec_value = tk.Label(self.upper_right_frame, text="")
        self.dec_value.grid(row=0, column=4, sticky="e")

        self.ha_label = tk.Label(self.upper_right_frame, text="HA")
        self.ha_label.grid(row=1, column=0, sticky="w")
        self.ha_label_value = tk.Label(self.upper_right_frame, text="")
        self.ha_label_value.grid(row=1, column=1, sticky="w")

        self.st_label = tk.Label(self.upper_right_frame, text="ST")
        self.st_label.grid(row=1, column=3, sticky="e")
        self.st_label_value = tk.Label(self.upper_right_frame, text="")
        self.st_label_value.grid(row=1, column=4, sticky="e")

        self.az_label = tk.Label(self.upper_right_frame, text="Azi.")
        self.az_label.grid(row=2, column=0, sticky="w")
        self.az_label_value = tk.Label(self.upper_right_frame, text="")
        self.az_label_value.grid(row=2, column=1, sticky="w")

        self.alt_label = tk.Label(self.upper_right_frame, text="Alt")
        self.alt_label.grid(row=2, column=3, sticky="w")
        self.alt_label_value = tk.Label(self.upper_right_frame, text="")
        self.alt_label_value.grid(row=2, column=4, sticky="w")

        self.am_label = tk.Label(self.upper_right_frame, text="AM")
        self.am_label.grid(row=3, column=3, sticky="w")
        self.am_label_value = tk.Label(self.upper_right_frame, text="")
        self.am_label_value.grid(row=3, column=4, sticky="w")

        self.dome_az_label = tk.Label(self.upper_right_frame, text="Daz")
        self.dome_az_label.grid(row=3, column=0, sticky="w")
        self.dome_az_label_value = tk.Label(self.upper_right_frame, text="")
        self.dome_az_label_value.grid(row=3, column=1, sticky="w")
        self.focus = tk.Label(self.upper_right_frame, text="Focus")
        self.focus.grid(row=4, column=0, sticky="w")
        self.focus_value = tk.Label(self.upper_right_frame, text="NaN")
        self.focus_value.grid(row=4, column=1, sticky="w")

        # Create Labels upper left quadrant
        self.tdate = tk.Label(self.upper_left_frame, text="Date")
        self.tdate.grid(row=0, column=0, sticky="w")
        self.UT_label = tk.Label(self.upper_left_frame, text="UT")
        self.UT_label.grid(row=1, column=0, sticky="w")
        self.UT_label_value = tk.Label(self.upper_left_frame, text="")
        self.UT_label_value.grid(row=1, column=1, sticky="w")

        self.JD_label = tk.Label(self.upper_left_frame, text="JD")
        self.JD_label.grid(row=2, column=0, sticky="w")
        self.JD_label_value = tk.Label(self.upper_left_frame, text="")
        self.JD_label_value.grid(row=2, column=1, sticky="w")
        self.Telescope_label = tk.Label(self.upper_left_frame, text="Telescope:")
        self.Telescope_label.grid(row=3, column=0, sticky="w")
        self.Telescope_label_value = tk.Label(self.upper_left_frame, text="Idle")
        self.Telescope_label_value.grid(row=3, column=1, sticky="w")
        self.Shutter_label = tk.Label(self.upper_left_frame, text="Shutter:")
        self.Shutter_label.grid(row=4, column=0, sticky="W")
        self.Shutter_label_value = tk.Label(self.upper_left_frame, text="nan")
        self.Shutter_label_value.grid(row=4, column=1, sticky="W")

        self.Platform = tk.Label(self.upper_left_frame, text="Platform")
        self.Platform.grid(row=5, column=0, sticky="w")

        self.lights = tk.Label(self.upper_left_frame, text="Lights")
        self.lights.grid(row=6, column=0, sticky="w")

        # create label lower right
        self.target_name = tk.Label(self.lower_right_frame, text="Target ID:")
        self.target_name.grid(row=0, column=0, columnspan=2, sticky="w")
        # self.target_name_value=tk.Label(self.lower_right_frame,text="nan")
        # self.target_name_value.grid(row=0,column=1,sticky="w")

        self.target_ra = tk.Label(self.lower_right_frame, text="RA")
        self.target_ra.grid(row=1, column=0, sticky="we")
        self.target_ra_value = tk.Label(self.lower_right_frame, text="00 00 42")
        self.target_ra_value.grid(row=2, column=0, sticky="w")
        self.target_dec = tk.Label(self.lower_right_frame, text="DEC")
        self.target_dec.grid(row=1, column=1, sticky="we")
        self.target_dec_value = tk.Label(self.lower_right_frame, text="00 00 42")
        self.target_dec_value.grid(row=2, column=1, sticky="w")

        # Add buttons to the button frame
        self.button_frame = self.upper_right_frame2
        self.slew_button = tk.Button(
            self.button_frame, text="SLEW", command=self.confirm_slew
        )
        self.slew_button.grid(row=0, column=0)

        self.tracking_button = tk.Button(
            self.button_frame,
            text="TRACKING",
            command=lambda: self.send_command("TRACKING"),
        )
        self.tracking_button.grid(row=0, column=1)

        style = ttk.Style()
        style.configure("TButton", padding=6, relief="raised")
        style.configure(
            "TButtonPressed", padding=6, relief="sunken", background="green"
        )

        self.lights_button = ttk.Button(
            self.button_frame, text="LIGHTS OFF", command=self.toggle_lights
        )
        self.lights_button.grid(row=1, column=1)

        self.target_button = tk.Button(
            self.button_frame, text="Target", command=self.open_variable_dialog
        )
        self.target_button.grid(row=1, column=0)

        self.stop_button = tk.Button(
            self.button_frame, text="STOP", command=lambda: self.send_command("STOP")
        )
        self.stop_button.grid(row=2, column=0, columnspan=2, sticky="we")

        self.set_frame_font(self.upper_right_frame, font=("Helvetica", 22), fg="black")
        self.set_frame_font(self.lower_right_frame, font=("Helvetica", 14))
        self.set_frame_font(self.upper_left_frame, font=("Helvetica", 14), fg="black")

        self.center_x = 100
        self.center_y = 100
        self.radius = 80

        self.short_side = self.radius * 0.2
        self.long_side = self.radius

        self.image_label = tk.Label(self.lower_right_frame)
        self.image_label.pack(pady=10)

        self.draw_circle()

        self.rectangle = self.draw_rectangle(self.angle)

        self.update_values()

        # Set the font and color for all labels in the upper right frame

    def draw_circle(self):
        self.canvas.create_oval(
            self.center_x - self.radius,
            self.center_y - self.radius,
            self.center_x + self.radius,
            self.center_y + self.radius,
            outline="black",
            width=3,
        )

    def confirm_slew(self):
        if messagebox.askokcancel("Confirm", "Are you sure you want to SLEW?"):
            self.send_command("SLEW")

    def toggle_lights(self):
        self.dome_lights.set(not self.dome_lights.get())
        command = "LIGHTS ON" if self.dome_lights.get() else "LIGHTS OFF"
        self.send_command(command)
        self.update_lights_button(self.dome_lights.get())

    def update_lights_button(self, status):
        self.dome_lights.set(status)
        command = "LIGHTS ON" if self.dome_lights.get() else "LIGHTS OFF"
        self.lights_button.config(text=command)
        # Update button appearance based on the state
        style = ttk.Style()
        if self.dome_lights.get():
            style.configure("TButton", background="green", relief="sunken")
        else:
            style.configure("TButton", background="SystemButtonFace", relief="raised")

    def draw_rectangle(self, angle):
        # angle=-90
        rad = math.radians(angle - 90)
        cos_val = math.cos(rad)
        sin_val = math.sin(rad)

        points = [
            self.center_x + cos_val * (-self.short_side) - sin_val * (-self.short_side),
            self.center_y + sin_val * (-self.short_side) + cos_val * (-self.short_side),
            self.center_x + cos_val * (self.long_side) - sin_val * (-self.short_side),
            self.center_y + sin_val * (self.long_side) + cos_val * (-self.short_side),
            self.center_x + cos_val * (self.long_side) - sin_val * (self.short_side),
            self.center_y + sin_val * (self.long_side) + cos_val * (self.short_side),
            self.center_x + cos_val * (-self.short_side) - sin_val * (self.short_side),
            self.center_y + sin_val * (-self.short_side) + cos_val * (self.short_side),
        ]

        return self.canvas.create_polygon(points, outline="blue", fill="", width=3)

    def update_values(self):
        # print("ci passo")

        try:
            # Fetch the new values from a JSON structure (example URL)
            # response = requests.get("http://example.com/data.json")
            # data = response.json()

            response = self.sendToTCS()
            data = response
            # print("................................")
            # print(data)

            try:
                shutter_status = self.queryTCS({"Command": "SHUTTER"})

                shutter = [0, "Open", "Close"][shutter_status["Shutter"]]
            except:
                print("error fetching shutter")
                # shutter_status={"Shutter":0}

            # print("Shutter is ",shutter_status)
            # What time is it
            # current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            current_time = datetime.now(UTC).strftime("%H:%M:%S")
            current_date = datetime.now(UTC).strftime("%Y-%m:%d")
            self.UT_label_value.config(text=current_time)
            self.tdate.config(text="Date: " + current_date)

            # Populate variables
            try:
                object_name = "Target ID:" + data["OBJ_Name"]
                obj_ra = self.ra_to_hms(data["OBJ_RA"])
                obj_dec = self.dec_to_dms(data["OBJ_Dec"])
            except:
                object_name = "NaN"
                obj_ra = "NaN"
                obj_dec = "NaN"
                print("Cant set obj")
                pass
            azimuth = float(data["Azi"])

            platform = ["Platform raised", "Platform down"]
            lights = ["Lights off", "Lights On"]
            platform_status = data["Platformdown"]
            domelights_status = data["DomeLights"]
            self.dome_lights.set(domelights_status)
            # print ("dome lights",self.dome_lights.get())
            self.update_lights_button(domelights_status)

            angle = data["Dome_az"]

            ra = data["RA_ICRS"]
            ra = self.ra_to_hms(ra)
            dec = data["Dec_ICRS"]
            dec = self.dec_to_dms(dec)

            lst = self.ra_to_hms(data["LST"])

            altitude = float(data["Alt"])
            azimuth_rq = float(data["Dome_az_rq"])

            ha = self.ra_to_hms(data["HA"])
            focuspos = data["FocusPos"]
            amass = f"{1.0 / (math.cos(math.radians(90.0 - altitude))):.2f}"
            jd = "{:.1f}".format(data["JD"])
            tracking = data["Tracking"]
            if tracking == 1:
                self.Telescope_label_value.config(text="Tracking")
            elif tracking == 0:
                self.Telescope_label_value.config(text="Idle")

            # Update labels
            self.ra_value.config(text=str(ra), fg="green")
            self.dec_value.config(text=str(dec), fg="green")
            self.az_label_value.config(text=f"{azimuth:05.1f}")
            self.alt_label_value.config(text=f"{altitude:05.1f}")
            self.ha_label_value.config(text=str(ha))
            self.am_label_value.config(text=str(amass))
            self.st_label_value.config(text=lst)
            self.JD_label_value.config(text=jd)
            self.dome_az_label_value.config(text=f"{angle:04.1f}")
            self.target_name.config(text=object_name)
            self.target_ra_value.config(text=obj_ra)
            self.target_dec_value.config(text=obj_dec)
            self.focus_value.config(text=focuspos)
            self.Shutter_label_value.config(text=shutter)
            color_warning = ["red", "black"]
            self.Platform.config(
                text=platform[platform_status], fg=color_warning[platform_status]
            )
            self.lights.config(
                text=lights[domelights_status], fg=color_warning[not domelights_status]
            )

        except Exception as e:
            print(f"Error fetching values: {e}")

        # Update Buttons

        # Update the rectangle's position
        self.canvas.delete(self.rectangle)
        self.rectangle = self.draw_rectangle(angle)
        # Update the red point position
        self.set_point(azimuth_rq, altitude)
        # print value to debug
        # print(ra,dec,azimuth,altitude,angle,amass)

        # Schedule the next update
        self.root.after(2000, self.update_values)

    def set_point(self, azimuth, altitude):
        try:
            # Convert altitude to a distance from the center (0 to radius)
            distance = self.radius * (1 - altitude / 90)

            # Negate the azimuth to align with the rectangle's angle
            azimuth = 90 - azimuth

            # Convert azimuth and distance to Cartesian coordinates
            rad = math.radians(azimuth)
            x = self.center_x + distance * math.cos(rad)
            y = self.center_y - distance * math.sin(rad)

            # Remove the previous point if it exists
            if self.point:
                self.canvas.delete(self.point)

            # Draw the new point
            rad = 5
            self.point = self.canvas.create_oval(
                x - rad, y - rad, x + rad, y + rad, fill="red"
            )

        except ValueError:
            print("Invalid azimuth or altitude")

    def toggle_lights(self):  # noqa: F811
        pass

    def sendToTCS(self):  # noqa: N802
        json_pack = {"Command": "STATUS"}

        # print(json_pack)
        # Create a TCP socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

        # Connect to the server on port 50000
        # sock.connect(("localhost", 50000))
        sock.connect(("10.8.80.53", 50000))

        # Encode the JSON packet to bytes
        json_packet_bytes = json.dumps(json_pack).encode()

        # Send the JSON packet to the server
        sock.sendall(json_packet_bytes)

        # Receive the response from the server
        response_bytes = sock.recv(1024)

        # Decode the response from bytes to JSON
        response_json = json.loads(response_bytes)

        # Print out the response
        # print(response_json)

        # Close the socket
        sock.close()
        self.tcs_response = response_json
        return self.tcs_response

    def send_command(self, command):
        # print(command)
        pass

    #     json_pack={command}
    # #print(json_pack)
    #     # Create a TCP socket
    #     sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # # Connect to the server on port 50000
    #     sock.connect(("localhost", 50000))

    #     # Encode the JSON packet to bytes
    #     json_packet_bytes = json.dumps(json_pack).encode()

    #     # Send the JSON packet to the server
    #     sock.sendall(json_packet_bytes)

    #     # Receive the response from the server
    #     response_bytes = sock.recv(1024)

    #     # Decode the response from bytes to JSON
    #     response_json = json.loads(response_bytes)

    #     # Print out the response
    #     #print(response_json)

    #     # Close the socket
    #     sock.close()
    #     self.tcs_response=response_json
    #     return self.tcs_response

    def queryTCS(self, command):  # noqa: N802
        json_pack = command
        # print(json_pack)
        # Create a TCP socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

        # Connect to the server on port 50000
        sock.connect(("10.8.80.53", 50000))

        # Encode the JSON packet to bytes
        json_packet_bytes = json.dumps(json_pack).encode()

        # Send the JSON packet to the server
        sock.sendall(json_packet_bytes)

        # Receive the response from the server
        response_bytes = sock.recv(1024)

        # Decode the response from bytes to JSON
        response_json = json.loads(response_bytes)

        # Print out the response
        # print(response_json)

        # Close the socket
        sock.close()
        self.tcs_response = response_json
        return self.tcs_response

    def ra_to_hms(self, ra_degrees):
        """
        Convert Right Ascension from degrees to hours, minutes, and seconds.

        Parameters:
        ra_degrees (float): Right Ascension in degrees.

        Returns:
        tuple: (hours, minutes, seconds) - RA in hours, minutes, and seconds.
        """

        # Convert degrees to hours

        ra_hours = ra_degrees / 15.0

        # Extract hours
        hours = int(ra_hours)
        if hours < 0:
            sign = -1
        else:
            sign = 1

        # Extract minutes from the remaining decimal part
        minutes = int((ra_hours - hours) * 60)

        # Extract seconds from the remaining decimal part
        seconds = (ra_hours - hours - minutes / 60) * 3600

        seconds = abs(seconds)
        hours = abs(hours)
        minutes = abs(minutes)
        outputstring = f"{hours:02d} {minutes:02d} {seconds:03.1f}"

        if sign < 0:
            outputstring = "-" + outputstring

        return outputstring

    def dec_to_dms(self, dec_degrees):
        """
        Convert Declination from degrees to a string in degrees, minutes, and seconds.

        Parameters:
        dec_degrees (float): Declination in degrees.

        Returns:
        str: Dec in the format "±dd mm ss.ss"
        """
        # Check if the declination is negative
        sign = "-" if dec_degrees < 0 else "+"

        # Absolute value for conversion
        dec_degrees = abs(dec_degrees)

        # Extract degrees
        degrees = int(dec_degrees)

        # Extract minutes from the remaining decimal part
        minutes = int((dec_degrees - degrees) * 60)

        # Extract seconds from the remaining decimal part
        seconds = (dec_degrees - degrees - minutes / 60) * 3600

        return f"{sign}{degrees:02d} {minutes:02d} {seconds:04.1f}"

    def set_frame_font(self, frame, font=("Helvetica", 24), fg="black"):
        for widget in frame.winfo_children():
            if isinstance(widget, tk.Label):
                widget.config(font=font, fg=fg)

    def hms_string_to_ra(self, ra_string):
        """
        Convert Right Ascension from a string in the format "hh mm ss.s" to degrees.

        Parameters:
        ra_string (str): Right Ascension in the format "hh mm ss.s".

        Returns:
        float: Right Ascension in degrees.
        """
        # Split the string into hours, minutes, and seconds
        h, m, s = map(float, ra_string.split())

        # Convert to degrees
        ra_degrees = (h + m / 60.0 + s / 3600.0) * 15.0
        return ra_degrees

    def dms_string_to_dec(self, dec_string):
        """
        Convert Declination from a string in the format "+dd mm ss.s" or "-dd mm ss.s" to degrees.

        Parameters:
        dec_string (str): Declination in the format "+dd mm ss.s" or "-dd mm ss.s".

        Returns:
        float: Declination in degrees.
        """
        # Extract the sign
        sign = 1 if dec_string[0] == "+" else -1

        # Remove the sign from the string and split into degrees, minutes, and seconds
        d, m, s = map(float, dec_string[1:].split())

        # Convert to degrees
        dec_degrees = sign * (d + m / 60.0 + s / 3600.0)
        return dec_degrees

    def load_image(self):
        image_url = (
            "https://weather.lco.cl/casca/latestred.png"  # Replace with your image URL
        )

        response = requests.get(image_url, verify=False)
        image = Image.open(BytesIO(response.content))

        # Get the dimensions of the frame
        frame_width = self.lower_right_frame2.winfo_width()
        frame_height = self.lower_right_frame2.winfo_height()

        # Calculate the scaling factors for width and height
        width_ratio = frame_width / image.width
        height_ratio = frame_height / image.height

        # Choose the smaller scaling factor to ensure that the image fits within the frame
        scaling_factor = min(width_ratio, height_ratio)

        # Resize the image with the calculated scaling factor
        new_width = int(image.width * scaling_factor)
        new_height = int(image.height * scaling_factor)
        new_width = 200
        new_height = 200
        # print(image.width*scaling_factor,new_width,new_height)
        resized_image = image.resize(
            (new_width, new_height), PIL.Image.Resampling.LANCZOS
        )

        # Save the resized image
        # save_path = "resized_image.jpg"
        # im=resized_image.convert('RGB')
        # im.save(save_path)
        print("Getting the image")
        # Convert the resized image to PhotoImage
        photo = ImageTk.PhotoImage(resized_image)

        # Display the image in the lower left frame
        if self.image_label:
            self.image_label.destroy()
        self.image_label = tk.Label(self.lower_right_frame2, image=photo)
        self.image_label.image = photo  # Keep a reference to avoid garbage collection
        self.image_label.pack()

        # Schedule the next image load after 1 minute
        # threading.Timer(5, self.load_image).start()

    def open_variable_dialog(self):
        self.dialog = tk.Toplevel(self.root)
        self.dialog.title("Set Variables")

        ttk.Label(self.dialog, text="Variable 1:").grid(
            row=0, column=0, padx=10, pady=5
        )
        self.var1_entry = ttk.Entry(self.dialog)
        self.var1_entry.grid(row=0, column=1, padx=10, pady=5)

        ttk.Label(self.dialog, text="Variable 2:").grid(
            row=1, column=0, padx=10, pady=5
        )
        self.var2_entry = ttk.Entry(self.dialog)
        self.var2_entry.grid(row=1, column=1, padx=10, pady=5)

        ttk.Label(self.dialog, text="Variable 3:").grid(
            row=2, column=0, padx=10, pady=5
        )
        self.var3_entry = ttk.Entry(self.dialog)
        self.var3_entry.grid(row=2, column=1, padx=10, pady=5)

        ok_button = ttk.Button(self.dialog, text="OK", command=self.submit_variables)
        ok_button.grid(row=3, column=0, padx=10, pady=10)

        cancel_button = ttk.Button(
            self.dialog, text="Cancel", command=self.dialog.destroy
        )
        cancel_button.grid(row=3, column=1, padx=10, pady=10)

    def submit_variables(self):
        var1 = self.var1_entry.get()
        var2 = self.var2_entry.get()
        var3 = self.var3_entry.get()

        var2 = self.hms_string_to_ra(str(var2))
        var3 = self.dms_string_to_dec(str(var3))

        r = self.queryTCS(
            {
                "Command": "NEXTOBJ",
                "Object": var1,
                "RA": var2,
                "Dec": var3,
                "Equinox": 2000.0,
            }
        )
        print(r)
        # Process the variables as needed
        print(
            {
                "Command": "NEXTOBJ",
                "Object": var1,
                "RA": var2,
                "Dec": var3,
                "Equinox": 2000.0,
            }
        )

        # Close the dialog
        self.dialog.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    # root.geometry("800x400")  # Set a fixed size for the window
    # root.resizable(False, False)  # Disable resizing of the window

    root.grid_rowconfigure(0, weight=1)
    root.grid_rowconfigure(1, weight=1)
    root.grid_columnconfigure(0, weight=1)
    root.grid_columnconfigure(1, weight=1)
    app = RotatingRectangleApp(root)
    root.mainloop()
