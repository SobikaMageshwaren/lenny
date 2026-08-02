import os
import zipfile
import urllib.request
import io
import shutil

REPO_URL_MAIN = "https://github.com/ChatPRD/lennys-podcast-transcripts/archive/refs/heads/main.zip"
REPO_URL_MASTER = "https://github.com/ChatPRD/lennys-podcast-transcripts/archive/refs/heads/master.zip"
DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "data"))
TRANSCRIPTS_DIR = os.path.join(DATA_DIR, "transcripts")

def download_and_extract():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
        
    print("Downloading transcripts repository...")
    zip_data = None
    
    # Try downloading from main first, then master
    for url in [REPO_URL_MAIN, REPO_URL_MASTER]:
        try:
            print(f"Trying to download from {url}...")
            with urllib.request.urlopen(url) as response:
                if response.status == 200:
                    zip_data = response.read()
                    print("Download successful!")
                    break
        except Exception as e:
            print(f"Failed to download from {url}: {e}")
            
    if not zip_data:
        raise Exception("Could not download transcripts from GitHub repository (checked main and master branches).")
        
    print("Extracting zip archive...")
    temp_extract_dir = os.path.join(DATA_DIR, "temp_extract")
    if os.path.exists(temp_extract_dir):
        shutil.rmtree(temp_extract_dir)
    os.makedirs(temp_extract_dir)
    
    with zipfile.ZipFile(io.BytesIO(zip_data)) as z:
        z.extractall(temp_extract_dir)
        
    # Find the extracted folder (typically lennys-podcast-transcripts-main or similar)
    extracted_folders = os.listdir(temp_extract_dir)
    if not extracted_folders:
        raise Exception("Extracted folder is empty!")
        
    root_extracted_folder = os.path.join(temp_extract_dir, extracted_folders[0])
    
    # If the destination transcripts directory already exists, clear it
    if os.path.exists(TRANSCRIPTS_DIR):
        shutil.rmtree(TRANSCRIPTS_DIR)
    os.makedirs(TRANSCRIPTS_DIR)
    
    # Move files from the root of the zip extract to the transcripts folder
    print(f"Moving files from {root_extracted_folder} to {TRANSCRIPTS_DIR}...")
    files_moved = 0
    for root, dirs, files in os.walk(root_extracted_folder):
        for file in files:
            if file.endswith((".txt", ".md")):
                src_path = os.path.join(root, file)
                # Keep original filename or subdirectory structure if any
                rel_path = os.path.relpath(src_path, root_extracted_folder)
                dest_path = os.path.join(TRANSCRIPTS_DIR, rel_path)
                
                os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                shutil.copy2(src_path, dest_path)
                files_moved += 1
                
    # Clean up temp folder
    shutil.rmtree(temp_extract_dir, ignore_errors=True)
    print(f"Ingestion baseline complete. Successfully extracted {files_moved} transcript files.")

if __name__ == "__main__":
    download_and_extract()
