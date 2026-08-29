import os
from pathlib import Path

# Original 22 classes (index matches class ID):
# 0:bus, 1:bus_bus_accident, 2:bus_object_accident, 3:bus_person_accident,
# 4:bus_truck_accident, 5:car, 6:car_bus_accident, 7:car_car_accident,
# 8:car_motorcycle_accident, 9:car_object_accident, 10:car_person_accident,
# 11:car_truck_accident, 12:motorcycle, 13:motorcycle_bus_accident,
# 14:motorcycle_motorcycle_accident, 15:motorcycle_object_accident,
# 16:motorcycle_person_accident, 17:motorcycle_truck_accident,
# 18:truck, 19:truck_object_accident, 20:truck_person_accident,
# 21:truck_truck_accident

VEHICLE_IDS = {0, 5, 12, 18}  # bus, car, motorcycle, truck

def remap(class_id):
    return 0 if class_id in VEHICLE_IDS else 1

def relabel_folder(labels_dir):
    labels_dir = Path(labels_dir)
    count = 0
    for txt_file in labels_dir.glob("*.txt"):
        lines = txt_file.read_text().strip().splitlines()
        new_lines = []
        for line in lines:
            if not line.strip():
                continue
            parts = line.split()
            parts[0] = str(remap(int(parts[0])))
            new_lines.append(" ".join(parts))
        txt_file.write_text("\n".join(new_lines) + "\n")
        count += 1
    print(f"  Relabeled {count} files in {labels_dir}")

base = Path("/home/eizen-ait/prasad/Vehicle-Accident-2")

for split in ["train", "valid", "test"]:
    print(f"Processing {split}...")
    relabel_folder(base / split / "labels")

# Update data.yaml
yaml_path = base / "data.yaml"
content = yaml_path.read_text()

# Replace the names and nc
import re
new_yaml = re.sub(r"names:.*?nc: \d+", "names:\n- vehicle\n- accident\nnc: 2", content, flags=re.DOTALL)
yaml_path.write_text(new_yaml)
print("\nUpdated data.yaml")
print("\nDone! Classes are now: 0=vehicle, 1=accident")
