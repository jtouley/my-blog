# Records mcp_race.sh to assets/images/rewrite-mcp-startup.{mp4,gif}. Run from the my-blog root with HDR, LAB and
# LAKE set as mcp_race.sh describes:   vhs assets/images/src/rewrite/mcp_startup.tape
Output assets/images/rewrite-mcp-startup.mp4
Output assets/images/rewrite-mcp-startup.gif

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 18
Set Width 760
Set Height 260
Set Padding 24
Set Framerate 30
Set Theme { "name": "BlogDark", "black": "#0f172a", "red": "#f87171", "green": "#14b8a6", "yellow": "#f59e0b", "blue": "#38bdf8", "magenta": "#c084fc", "cyan": "#2dd4bf", "white": "#e2e8f0", "brightBlack": "#64748b", "brightRed": "#fca5a5", "brightGreen": "#5eead4", "brightYellow": "#fcd34d", "brightBlue": "#7dd3fc", "brightMagenta": "#d8b4fe", "brightCyan": "#99f6e4", "brightWhite": "#f8fafc", "background": "#0f172a", "foreground": "#e2e8f0", "selection": "#334155", "cursor": "#14b8a6" }

Hide
Type "cd assets/images/src/rewrite && PS1='$ ' && clear"
Enter
Show

Type "./mcp_race.sh"
Sleep 400ms
Enter

# about 1.7 s for the Python side, then a 2.5 s hold on the final frame
Sleep 4500ms
