import os
import time
from typing import Dict, List, Tuple

class RegionTimeTracker:
    def __init__(self, regionNames: List[str]) -> None:
        self.regionNames = regionNames
        self.vehicleDwellHistory: Dict[str, float] = {region: 0.0 for region in regionNames}
        self.vehicleStartTime: Dict[str, Dict[str, float]] = {}  # region -> vehicleId -> time

    def logVehicleEntry(self, region: str, vehicleId: str) -> None:
        if region not in self.vehicleStartTime:
            self.vehicleStartTime[region] = {}
        if vehicleId not in self.vehicleStartTime[region]:
            self.vehicleStartTime[region][vehicleId] = time.time()

    def logVehicleExit(self, region: str, vehicleId: str) -> None:
        if region in self.vehicleStartTime and vehicleId in self.vehicleStartTime[region]:
            entryTime = self.vehicleStartTime[region][vehicleId]
            dwellDuration = time.time() - entryTime
            self.vehicleDwellHistory[region] += dwellDuration
            del self.vehicleStartTime[region][vehicleId]

    def getDwellTimes(self) -> Dict[str, float]:
        currentDwellTimes = self.vehicleDwellHistory.copy()
        now = time.time()
        # Add ongoing dwell times
        for region, vehicles in self.vehicleStartTime.items():
            for vehicleId, entryTime in vehicles.items():
                currentDwellTimes[region] += (now - entryTime)
        return currentDwellTimes

    def writeTimesToFile(self, filePath: str = "outputs/totalTimeInRegion.txt") -> None:
        times = self.getDwellTimes()
        os.makedirs(os.path.dirname(filePath), exist_ok=True)
        try:
            with open(filePath, "w") as f:
                for region, duration in times.items():
                    f.write(f"{region}: {duration:.2f} seconds\n")
        except Exception as e:
            print(f"Error writing region times: {e}")
