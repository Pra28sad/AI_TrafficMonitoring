import requests
import os

def download_weights():
    url = "https://uatapi.antz.ril.com/api/upload/multi/file/ml/5/detectionWeights.pt"
    output_file = "detectionWeights.pt"
    
    try:
        print(f"Downloading weights from {url}")
        response = requests.get(url, stream=True)
        response.raise_for_status()  # Raise an exception for bad status codes
        
        # Save the file
        with open(output_file, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        
        print(f"Successfully downloaded weights to {output_file}")
        return True
    
    except requests.exceptions.RequestException as e:
        print(f"Error downloading weights: {e}")
        return False

if __name__ == "__main__":
    download_weights()