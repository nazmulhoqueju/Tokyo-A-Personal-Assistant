import os
os.system("mode 40,5")

def cmd():
	while True:
		Data = input("Command : ")
		File = open("SpeechRecognition.txt", "w")
		File.write(Data)
		File.close()

cmd()