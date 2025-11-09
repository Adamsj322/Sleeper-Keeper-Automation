import requests
import csv
import pandas as pd
from datetime import datetime

LEAGUE_ID = "1177784865645268992"

def fetch_league_drafts(league_id):
    """
    Fetch all drafts associated with a league
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/drafts"
    
    print(f"Fetching drafts for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        drafts_data = response.json()
        print(f"Successfully fetched {len(drafts_data)} draft(s)")
        return drafts_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching drafts: {e}")
        return None

def fetch_draft_picks(draft_id):
    """
    Fetch all picks from a specific draft
    """
    url = f"https://api.sleeper.app/v1/draft/{draft_id}/picks"
    
    print(f"Fetching picks for draft {draft_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        picks_data = response.json()
        print(f"Successfully fetched {len(picks_data)} picks")
        return picks_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching draft picks: {e}")
        return None

def fetch_league_users(league_id):
    """
    Fetch all users from a Sleeper league
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/users"
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        users_data = response.json()
        return users_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching users: {e}")
        return None

def load_player_data(filename=None):
    """
    Load player data from the CSV file
    """
    import glob
    import os
    
    if filename is None:
        player_files = glob.glob("sleeper_players_*.csv")
        if player_files:
            filename = max(player_files, key=os.path.getctime)
            print(f"Using player file: {filename}")
        else:
            filename = "sleeper_players.csv"
    
    try:
        df = pd.read_csv(filename)
        print(f"Loaded {len(df)} players from {filename}")
        return df
    except FileNotFoundError:
        print(f"Warning: {filename} not found. Player names may not be available.")
        return None
    except Exception as e:
        print(f"Error loading player data: {e}")
        return None

def create_draft_dataframe(picks_data, users_data, players_df, draft_info):
    """
    Create a dataframe with draft picks joined with player names and user info
    """
    if picks_data is None:
        return None
    
    # Create user lookup dictionary
    user_lookup = {}
    if users_data:
        for user in users_data:
            user_lookup[user['user_id']] = {
                'username': user.get('display_name', 'Unknown'),
                'team_name': user.get('metadata', {}).get('team_name', '')
            }
    
    # Create player lookup dictionary from players dataframe
    player_lookup = {}
    if players_df is not None:
        player_lookup = players_df.set_index('player_id').to_dict('index')
    
    draft_list = []
    
    for pick in picks_data:
        player_id = pick.get('player_id')
        picked_by = pick.get('picked_by')
        
        # Get user info
        owner_info = user_lookup.get(picked_by, {})
        username = owner_info.get('username', 'Unknown')
        team_name = owner_info.get('team_name', '')
        
        # Get player info
        player_info = player_lookup.get(player_id, {})
        
        # Get auction amount, ensure it's an integer
        amount = pick.get('metadata', {}).get('amount', 0)
        try:
            amount = int(amount) if amount else 0
        except (ValueError, TypeError):
            amount = 0

        draft_list.append({
            'pick_no': pick.get('pick_no'),
            'round': pick.get('round'),
            'draft_slot': pick.get('draft_slot'),
            'player_id': player_id,
            'full_name': player_info.get('full_name', 'Unknown'),
            'first_name': player_info.get('first_name', ''),
            'last_name': player_info.get('last_name', ''),
            'position': player_info.get('position', ''),
            'team': player_info.get('team', ''),
            'picked_by': picked_by,
            'username': username,
            'team_name': team_name,
            'amount': amount,  # Auction amount
            'draft_type': draft_info.get('type', 'unknown')
        })
    
    return pd.DataFrame(draft_list)

def main():
    # Fetch league drafts
    drafts = fetch_league_drafts(LEAGUE_ID)

    if not drafts:
        print("No drafts found for this league")
        return

    # Create output directory
    import os
    output_dir = "draft_output"
    os.makedirs(output_dir, exist_ok=True)

    # Fetch users
    users_data = fetch_league_users(LEAGUE_ID)

    # Load player data
    players_df = load_player_data()

    # Process each draft
    for i, draft in enumerate(drafts):
        draft_id = draft.get('draft_id')
        draft_type = draft.get('type', 'unknown')
        season = draft.get('season', 'unknown')
        
        print(f"\n=== Draft {i+1}: {draft_type} ({season}) ===")
        print(f"Draft ID: {draft_id}")
        
        # Fetch picks for this draft
        picks_data = fetch_draft_picks(draft_id)
        
        if not picks_data:
            continue
        
        # Create draft dataframe
        draft_df = create_draft_dataframe(picks_data, users_data, players_df, draft)
        
        if draft_df is None or draft_df.empty:
            print("No draft data to save")
            continue

        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(output_dir, f"draft_{LEAGUE_ID}_{season}_{timestamp}.csv")

        # Save to CSV
        draft_df.to_csv(filename, index=False)
        print(f"Successfully saved draft data to {filename}")
        print(f"Total picks: {len(draft_df)}")
        
        # Show summary
        if draft_type == 'auction':
            print("\n=== Auction Summary ===")
            summary = draft_df.groupby('username')['amount'].agg(['sum', 'count', 'mean']).round(2)
            summary.columns = ['Total Spent', 'Players', 'Avg Cost']
            print(summary.to_string())
            
            print("\n=== Top 10 Most Expensive Players ===")
            top_picks = draft_df.nlargest(10, 'amount')[['full_name', 'position', 'team', 'username', 'amount']]
            print(top_picks.to_string(index=False))
        else:
            print("\n=== Snake Draft Summary ===")
            summary = draft_df.groupby('username').size().reset_index(name='players_drafted')
            print(summary.to_string(index=False))

if __name__ == "__main__":
    main()