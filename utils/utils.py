def convertSecondsToHms(seconds):
    if seconds < 0:
        return "", "", ""
    
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    timeStrParts = []
    if hours > 0:
        timeStrParts.append(f"{int(hours)} hrs")
    if minutes > 0:
        timeStrParts.append(f"{int(minutes)} min")
    if seconds > 0 or not timeStrParts:
        timeStrParts.append(f"{int(seconds)} sec")
    
    return " ".join(timeStrParts)