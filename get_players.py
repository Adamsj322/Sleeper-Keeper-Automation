import requests
import csv
import json
import glob
import os
from datetime import datetime

def delete_old_player_files(exclude_file=None):
    """
    Delete old sleeper_players CSV files to keep only the newest one
    
    Args:
        exclude_file: The filename to exclude from deletion (the newly created file)
    """
    player_files = glob.glob("sleeper_players_*.csv")
    
    # Remove the newly created file from the deletion list
    if exclude_file and exclude_file in player_files:
        player_files.remove(exclude_file)
    
    if player_files:
        print(f"Found {len(player_files)} old player file(s) to delete")
        for file in player_files:
            try:
                os.remove(file)
                print(f"Deleted old file: {file}")
            except Exception as e:
                print(f"Error deleting {file}: {e}")
    else:
        print("No old player files found to delete")

def fetch_sleeper_players():
    """
    Fetch all player data from the Sleeper API
    """
    url = "https://api.sleeper.app/v1/players/nfl"
    
    print("Fetching player data from Sleeper API...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        players_data = response.json()
        print(f"Successfully fetched {len(players_data)} players")
        return players_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
        return None

def save_to_csv(players_data, filename="sleeper_players.csv"):
    """
    Save player data to a CSV file
    """
    if not players_data:
        print("No data to save")
        return
    
    # Convert dictionary to list of player dictionaries
    players_list = list(players_data.values())
    
    if not players_list:
        print("No players found in data")
        return
    
    # Get all possible field names from all players
    fieldnames = set()
    for player in players_list:
        fieldnames.update(player.keys())
    
    fieldnames = sorted(list(fieldnames))
    
    print(f"Writing data to {filename}...")
    
    try:
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for player in players_list:
                writer.writerow(player)
        
        print(f"Successfully saved {len(players_list)} players to {filename}")
    except Exception as e:
        print(f"Error writing to CSV: {e}")

def main():
    # Fetch player data
    players_data = fetch_sleeper_players()
    
    if players_data:
        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"sleeper_players_{timestamp}.csv"
        
        # Save to CSV
        save_to_csv(players_data, filename)
        
        # Delete old player files AFTER successfully creating the new one
        # Pass the new filename so it doesn't get deleted
        delete_old_player_files(exclude_file=filename)
        
        # Print sample of first player for verification
        if players_data:
            first_player = list(players_data.values())[0]
            print("\nSample player data:")
            print(json.dumps(first_player, indent=2)[:500] + "...")

if __name__ == "__main__":
    main()