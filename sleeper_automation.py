import requests
import csv
import json
import glob
import os
import logging
import pandas as pd
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('sleeper_automation.log'),
        logging.StreamHandler()
    ]
)

LEAGUE_ID = "1177784865645268992"

def fetch_sleeper_players():
    """
    Fetch all player data from the Sleeper API
    """
    url = "https://api.sleeper.app/v1/players/nfl"
    
    logging.info("Fetching player data from Sleeper API...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        players_data = response.json()
        logging.info(f"Successfully fetched {len(players_data)} players")
        return players_data
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching player data: {e}")
        return None

def fetch_league_rosters(league_id):
    """
    Fetch all rosters from a Sleeper league
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/rosters"
    
    logging.info(f"Fetching rosters for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        rosters_data = response.json()
        logging.info(f"Successfully fetched {len(rosters_data)} rosters")
        return rosters_data
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching rosters: {e}")
        return None

def fetch_league_users(league_id):
    """
    Fetch all users from a Sleeper league
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/users"
    
    logging.info(f"Fetching users for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        users_data = response.json()
        logging.info(f"Successfully fetched {len(users_data)} users")
        return users_data
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching users: {e}")
        return None

def fetch_draft_data(league_id):
    """
    Fetch draft data including picks
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/drafts"
    
    logging.info(f"Fetching drafts for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        drafts_data = response.json()
        
        if not drafts_data:
            logging.error("No drafts found for the league")
            return None
            
        # Get the most recent draft
        draft_id = drafts_data[0]['draft_id']
        
        # Fetch draft picks
        picks_url = f"https://api.sleeper.app/v1/draft/{draft_id}/picks"
        picks_response = requests.get(picks_url)
        picks_response.raise_for_status()
        picks_data = picks_response.json()
        
        logging.info(f"Successfully fetched {len(picks_data)} draft picks")
        return picks_data
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching draft data: {e}")
        return None

def process_data_and_create_csv(players_data, rosters_data, users_data, draft_data):
    """
    Process all the data and create a CSV file with player names and costs per team
    """
    try:
        # Create a mapping of user_id to display_name
        user_map = {user['user_id']: user.get('display_name', 'Unknown') for user in users_data}
        
        # Create a mapping of player_id to player name
        player_map = {
            player_id: f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
            for player_id, data in players_data.items()
        }
        
        # Create a mapping of draft picks (player_id to cost)
        draft_map = {pick['player_id']: pick['metadata']['amount'] for pick in draft_data if pick.get('metadata', {}).get('amount')}
        
        # Process rosters and create team data
        team_data = []
        for roster in rosters_data:
            team_name = user_map.get(roster['owner_id'], 'Unknown')
            players = roster.get('players', [])
            
            for player_id in players:
                if player_id in draft_map:
                    team_data.append({
                        'Team': team_name,
                        'Player': player_map.get(player_id, 'Unknown'),
                        'Cost': draft_map[player_id]
                    })
        
        # Create the output DataFrame
        df = pd.DataFrame(team_data)
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"team_rosters_{LEAGUE_ID}_{timestamp}.csv"
        
        # Save to CSV
        df.to_csv(filename, index=False)
        logging.info(f"Successfully created roster file: {filename}")
        
        return filename
    except Exception as e:
        logging.error(f"Error processing data: {e}")
        return None

def main():
    """
    Main function to run the automation
    """
    logging.info("Starting Sleeper data automation...")
    
    # Fetch all required data
    players_data = fetch_sleeper_players()
    if not players_data:
        logging.error("Failed to fetch player data. Exiting.")
        return
    
    rosters_data = fetch_league_rosters(LEAGUE_ID)
    if not rosters_data:
        logging.error("Failed to fetch roster data. Exiting.")
        return
    
    users_data = fetch_league_users(LEAGUE_ID)
    if not users_data:
        logging.error("Failed to fetch user data. Exiting.")
        return
    
    draft_data = fetch_draft_data(LEAGUE_ID)
    if not draft_data:
        logging.error("Failed to fetch draft data. Exiting.")
        return
    
    # Process data and create CSV
    output_file = process_data_and_create_csv(players_data, rosters_data, users_data, draft_data)
    
    if output_file:
        logging.info("Data automation completed successfully!")
    else:
        logging.error("Failed to complete data automation.")

if __name__ == "__main__":
    main()