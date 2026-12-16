import tkinter as tk





start = tk.Tk()

# disable the window bar
start.overrideredirect(1)

# set trasparency and make the window stay on top
start.attributes('-transparentcolor', 'white', '-topmost', True)

# set the background image
ps = tk.PhotoImage(file='img\\small.png')
tk.Label(start, bg='white', image=ps).pack()

# move the window to center
start.eval('tk::PlaceWindow . Center')



# schedule the window to close after 4 seconds
start.after(4000, start.destroy)


# run the main loop
start.mainloop()










