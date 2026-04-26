docker-compose build 
docker-compose up



:TH
CONTROLLER IP ADDRESS 192,168,42,100 ETHERNET ADDRESS 00-50-4C-40-72-A0
IHA UDP PORT 23 TO IP ADDRESS 192,168,42,1 PORT 55963
IHB TCP PORT 23 TO IP ADDRESS 192,168,42,1 PORT 64739
IHC AVAILABLE 
IHD AVAILABLE 
IHE AVAILABLE 
IHF AVAILABLE 


SSA=?
 0, 1, 32, 1, 9

# Disable DHCP
DH 0

# Static IP configuration
IA 10,7,45,146

# Renishaw encoder configuration 
SSm = n0,n1,n2,n3<o
 m  - Position register to use: A = Use TPA position register N = Use TDA position register
 n0 - Enable BiSS
 n1 - Number of Data bits, including zero padding bits
 n2 - Reserved
 n3 - Number of zero padding bits
 o  - Clock divider
SSN=1,33,33,0<4



SSN=1,32,0,0<14

#
SSN=1,33,0,0<9
SSN=1,33,0,0<10 # this
SSA=1,33,0,0<10
SSN=1,33,33,0<10 # this 2
SSN=1,32,0,0<10 # this 2

SSN=1,33,0,0<10

SSN=1,33,0,1<10

# tell position (main)



# Encoder error program

#start
SYAA==0;' Set Error bit = Active Low - Set Warning bit = Active Low
SSAA==1,27,27,0<4;' 26-bit linear encoder, add 1 bit for leading zero on Renishaw
TP;'Get absolute position
'... continue setup

EN
#SERERR
'Serial Error routine messages out to the host the type of error.
sercode=_SSA
IF (sercode & 1)
MG "BiSS Timeout" ENDIF
IF (sercode & 2)
MG "Invalid CRC" ENDIF
IF (sercode & 4)
MG "Warning Bit Set" ENDIF
IF (sercode & 8)
MG "Error Bit Set" ENDIF
RE


# Save all (BURN)
BN

# Full Reset
^R^S

# Servo motor configuration
MO A; ' motor OFF
MT 1; ' motor type - servo (for this controller)
BA A; ' brushless axis 
BM 1666.6667; ' brushless modulo (pulses per revolution) = Quad Encoder Resolution / Gear Ratio = 10_000 / 6 (= Number of Poles / 2 - pole pairs)
BZ <1000>1500;
BZA=3
### configuration okay! ####



<!-- BZ 3<1000 -->
<!-- BX  <10000
BXA = 0.46 ' 0.5 * continuous current rate = 0.74 / 0.8 = Amplifier gain (AG? converted to amps/volt)
BZ <1000>1500;' Length of electrical cycle in counts--required setting for commutation Commutate motor using 3 V and timeout after 1000 msec -->

TKA=9
SH A;' Enable motor, ready for commands


# jogging
MO A
BZA=3; '1st time only
SH A
JG 10000
JG -10000
BG ' begin
ST ' stop
MO


Ethernet adapter Ethernet:

   Connection-specific DNS Suffix  . :
   Description . . . . . . . . . . . : Intel(R) Ethernet Connection (23) I219-LM
   Physical Address. . . . . . . . . : 4C-D7-17-D5-0E-A3
   DHCP Enabled. . . . . . . . . . . : Yes
   Autoconfiguration Enabled . . . . : Yes
   Link-local IPv6 Address . . . . . : fe80::e5e3:366c:da22:fefb%14(Preferred)
   Autoconfiguration IPv4 Address. . : 169.254.167.2(Preferred)
   Subnet Mask . . . . . . . . . . . : 255.255.0.0
   Default Gateway . . . . . . . . . :
   DHCPv6 IAID . . . . . . . . . . . : 206362391
   DHCPv6 Client DUID. . . . . . . . : 00-01-00-01-2C-F7-FB-EB-4C-D7-17-D5-0E-A3
   NetBIOS over Tcpip. . . . . . . . : Enabled

   # after changing encoder port
   ' Renishaw's error and warning bits should both be interpreted as active - e-mail from Galil
   SYN=0 ' change to active low for error/warning bits. low.
   SSN=1,33,0,1<10
   SSN=1,33,33,0<10


# minimal configuration - do it with de encoder disconnected!
   ^R^S
   MT 1
   BN
   RS
   SSN=1,33,0,1<10

# motor configuration
MO A;
MT 1;
BA A;
BM 1666.6667;
BZ <1000>1500;
BZ <1500>2000;
BZA=3;
BN
RS

# jogging
MO A
BZA=3;
SH A
JG 10000
JG -10000
BG ' begin
ST ' stop
MO

# positions
NEG limit = 295043072
POS limit = 3276800

diameter to angle:
diameter = 952.5
length = 2992.36701058
angle = diameter * pi / 180
diameter = angle * 180 / pi

# brake
Digital Output 1 (pin 29)
Brake wait 100ms:
BW 100

MG @OUT[1]; ' show brake status


# position tracking
MO A
BZA=3
SH A
SPA=100000 
ACA=10000
DCA=10000
DPA=0
PAA=10000
BGA


# TDA = 107806720
# TPA = 0
