import requests
import csv
import pandas as pd
from datetime import datetime
import logging

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,  # Changed to DEBUG level for more detailed logging
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('sleeper_transactions.log'),
        logging.StreamHandler()
    ]
)

LEAGUE_ID = "1177784865645268992"

def fetch_league_drafts(league_id):
    """
    Fetch the draft information to get the draft timestamp
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/drafts"
    
    logging.info(f"Fetching drafts for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        drafts_data = response.json()
        if drafts_data:
            # Get the most recent draft's draft_id and created timestamp
            return drafts_data[0].get('created')
        return None
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching drafts: {e}")
        return None

def fetch_transactions(league_id, week):
    """
    Fetch all transactions for a specific week
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/transactions/{week}"
    
    logging.info(f"Fetching transactions for week {week}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        transactions = response.json()
        logging.info(f"Successfully fetched {len(transactions)} transactions for week {week}")
        return transactions
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching transactions for week {week}: {e}")
        return []

def fetch_league_users(league_id):
    """
    Fetch all users from the league to map user IDs to names
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/users"
    
    logging.info("Fetching league users...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        users = response.json()
        return {user['user_id']: user.get('display_name', 'Unknown') for user in users}
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching users: {e}")
        return {}

def fetch_players():
    """
    Fetch all player data from Sleeper API
    """
    url = "https://api.sleeper.app/v1/players/nfl"
    
    logging.info("Fetching player data...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        players = response.json()
        return {
            player_id: f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
            for player_id, data in players.items()
        }
    except requests.exceptions.RequestException as e:
        logging.error(f"Error fetching players: {e}")
        return {}

def process_transaction(transaction, user_map, player_map):
    """
    Process a single transaction and return a list of transaction records
    """
    records = []
    
    # Debug logging
    logging.debug(f"Processing transaction: {transaction}")
    
    # Get basic transaction info
    transaction_id = transaction.get('transaction_id')
    created_time = datetime.fromtimestamp(transaction.get('created', 0) / 1000)  # Convert milliseconds to seconds
    status = transaction.get('status', 'unknown')
    type_ = transaction.get('type', 'unknown')
    
    logging.info(f"Processing transaction ID: {transaction_id}, Type: {type_}, Status: {status}")
    
    # Process adds (pickups/trades)
    adds = transaction.get('adds', {})
    drops = transaction.get('drops', {})
    
    # Handle FAAB or waiver bids
    settings = transaction.get('settings')
    waiver_bid = settings.get('waiver_bid', 0) if settings else 0
    
    # Process trades
    if type_ == 'trade':
        adds = transaction.get('adds') or {}
        drops = transaction.get('drops') or {}
        
        # In a trade, the adds dict has player_id: new_roster_id mapping
        for player_id, roster_id in adds.items():
            records.append({
                'date': created_time,
                'transaction_id': transaction_id,
                'type': 'trade',
                'team': user_map.get(roster_id, 'Unknown'),
                'action': 'received',
                'player': player_map.get(player_id, 'Unknown'),
                'waiver_bid': waiver_bid
            })
        
        # Similarly, drops dict has player_id: previous_roster_id mapping
        for player_id, roster_id in drops.items():
            records.append({
                'date': created_time,
                'transaction_id': transaction_id,
                'type': 'trade',
                'team': user_map.get(roster_id, 'Unknown'),
                'action': 'sent',
                'player': player_map.get(player_id, 'Unknown'),
                'waiver_bid': waiver_bid
            })
    
    # Process adds/drops
    else:
        adds = transaction.get('adds') or {}
        drops = transaction.get('drops') or {}
        
        for player_id, roster_id in adds.items():
            records.append({
                'date': created_time,
                'transaction_id': transaction_id,
                'type': type_,
                'team': user_map.get(roster_id, 'Unknown'),
                'action': 'added',
                'player': player_map.get(player_id, 'Unknown'),
                'waiver_bid': waiver_bid
            })
        
        for player_id, roster_id in drops.items():
            records.append({
                'date': created_time,
                'transaction_id': transaction_id,
                'type': type_,
                'team': user_map.get(roster_id, 'Unknown'),
                'action': 'dropped',
                'player': player_map.get(player_id, 'Unknown'),
                'waiver_bid': waiver_bid
            })
    
    return records

def main():
    logging.info("Starting transaction history collection...")

    # Create output directory
    import os
    output_dir = "transactions_output"
    os.makedirs(output_dir, exist_ok=True)

    # Get draft timestamp
    draft_timestamp = fetch_league_drafts(LEAGUE_ID)
    if not draft_timestamp:
        logging.error("Could not fetch draft information. Exiting.")
        return

    # Fetch user and player data
    user_map = fetch_league_users(LEAGUE_ID)
    player_map = fetch_players()

    if not user_map or not player_map:
        logging.error("Could not fetch required user or player data. Exiting.")
        return

    # Fetch transactions for all weeks (1-18 for NFL season)
    all_transactions = []
    for week in range(1, 19):
        transactions = fetch_transactions(LEAGUE_ID, week)
        for transaction in transactions:
            # Only process transactions after the draft
            if transaction.get('created', 0) > draft_timestamp:
                records = process_transaction(transaction, user_map, player_map)
                all_transactions.extend(records)

    if all_transactions:
        # Convert to DataFrame and sort by date
        df = pd.DataFrame(all_transactions)
        df = df.sort_values('date')

        # Generate filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = os.path.join(output_dir, f"transactions_{LEAGUE_ID}_{timestamp}.csv")

        # Save to CSV
        df.to_csv(filename, index=False)
        logging.info(f"Successfully created transaction history file: {filename}")
    else:
        logging.info("No transactions found after the draft.")

if __name__ == "__main__":
    main()