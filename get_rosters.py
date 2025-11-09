import requests
import csv
import pandas as pd
import glob
import os
import sys
from datetime import datetime

# Ensure proper encoding for console output
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.detach())

LEAGUE_ID = "1177784865645268992"

def fetch_league_info(league_id):
    """
    Fetch league information
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}"
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        league_data = response.json()
        print(f"League: {league_data.get('name', 'Unknown')}")
        return league_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching league info: {e}")
        return None

def fetch_league_rosters(league_id):
    """
    Fetch all rosters from a Sleeper league
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/rosters"
    
    print(f"Fetching rosters for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        rosters_data = response.json()
        print(f"Successfully fetched {len(rosters_data)} rosters")
        return rosters_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching rosters: {e}")
        return None

def fetch_league_users(league_id):
    """
    Fetch all users from a Sleeper league
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/users"
    
    print(f"Fetching users for league {league_id}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        users_data = response.json()
        print(f"Successfully fetched {len(users_data)} users")
        return users_data
    except requests.exceptions.RequestException as e:
        print(f"Error fetching users: {e}")
        return None

def fetch_draft_data(league_id):
    """
    Fetch draft data including picks, costs, and draft start time
    Returns: (draft_costs dict, draft_start_time in milliseconds)
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/drafts"

    print(f"Fetching drafts for league {league_id}...")

    try:
        response = requests.get(url)
        response.raise_for_status()
        drafts_data = response.json()

        if not drafts_data:
            print("No drafts found for the league")
            return None, None

        # Get the most recent draft
        draft = drafts_data[0]
        draft_id = draft['draft_id']

        # Get draft start time (in milliseconds since epoch)
        draft_start_time = draft.get('start_time') or draft.get('created')
        if draft_start_time:
            print(f"Draft started at: {datetime.fromtimestamp(draft_start_time / 1000)}")

        # Fetch draft picks
        picks_url = f"https://api.sleeper.app/v1/draft/{draft_id}/picks"
        picks_response = requests.get(picks_url)
        picks_response.raise_for_status()
        picks_data = picks_response.json()

        print(f"Successfully fetched {len(picks_data)} draft picks")

        # Create a mapping of player_id to draft cost
        draft_costs = {}
        for pick in picks_data:
            if pick.get('metadata', {}).get('amount'):
                draft_costs[pick['player_id']] = int(pick['metadata']['amount'])

        return draft_costs, draft_start_time
    except requests.exceptions.RequestException as e:
        print(f"Error fetching draft data: {e}")
        return None, None

def fetch_transactions(league_id, week):
    """
    Fetch all transactions for a specific week
    """
    url = f"https://api.sleeper.app/v1/league/{league_id}/transactions/{week}"
    
    print(f"Fetching transactions for week {week}...")
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        transactions = response.json()
        print(f"Successfully fetched {len(transactions)} transactions for week {week}")
        return transactions
    except requests.exceptions.RequestException as e:
        print(f"Error fetching transactions for week {week}: {e}")
        return []

def load_player_data(filename):
    """
    Load player data from the CSV file created by the previous script
    """
    try:
        df = pd.read_csv(filename)
        print(f"Loaded {len(df)} players from {filename}")
        return df
    except FileNotFoundError:
        print(f"Error: {filename} not found. Please run the player scraper first.")
        return None
    except Exception as e:
        print(f"Error loading player data: {e}")
        return None

def calculate_keeper_cost(draft_cost):
    """
    Calculate the keeper cost based on last year's draft cost.
    Pricing tiers:
    0-5: +$1
    6-15: +$3
    16-24: +$5
    25-44: +$8
    45+: +$10
    """
    if draft_cost <= 5:
        return draft_cost + 1
    elif draft_cost <= 15:
        return draft_cost + 3
    elif draft_cost <= 24:
        return draft_cost + 5
    elif draft_cost <= 44:
        return draft_cost + 8
    else:  # 45+
        return draft_cost + 10

def calculate_multi_year_keeper_costs(draft_cost, years=3):
    """
    Calculate keeper costs for multiple years.
    Returns a list of costs for each year [year1, year2, year3, ...]
    """
    costs = []
    current_cost = draft_cost
    for _ in range(years):
        current_cost = calculate_keeper_cost(current_cost)
        costs.append(current_cost)
    return costs

def create_roster_dataframe(rosters_data, users_data, players_df, all_transactions, draft_costs, draft_start_time):
    """
    Create a dataframe with roster information joined with player names.
    Mark dropped players as ineligible for keepers and include draft costs.
    Players added via waivers within 3 days of draft are keeper eligible.
    Calculates keeper cost based on pricing tiers.
    """
    if rosters_data is None or players_df is None:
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
    player_lookup = players_df.set_index('player_id').to_dict('index')

    # Calculate 3 days after draft in milliseconds (3 days = 259200000 milliseconds)
    THREE_DAYS_MS = 3 * 24 * 60 * 60 * 1000
    draft_grace_period_end = draft_start_time + THREE_DAYS_MS if draft_start_time else None

    if draft_grace_period_end:
        grace_period_date = datetime.fromtimestamp(draft_grace_period_end / 1000)
        print(f"\nDraft grace period ends: {grace_period_date}")

    # Track players that were either dropped or added (but not traded) during the season
    # EXCEPT for adds within 3 days of draft (unless they were later dropped)
    ineligible_players = set()
    grace_period_adds = set()
    dropped_players = set()

    for transaction in all_transactions:
        # Skip trades - traded players maintain keeper eligibility
        if transaction.get('type') == 'trade':
            continue

        transaction_time = transaction.get('created') or transaction.get('status_updated')

        # Track dropped players (if not part of a trade)
        if 'drops' in transaction and transaction['drops']:
            dropped_players.update(transaction['drops'].keys())

        # Track added players from waivers/free agents (if not part of a trade)
        if 'adds' in transaction and transaction['adds']:
            added_players = set(transaction['adds'].keys())

            # Check if this add was within 3 days of draft
            if draft_grace_period_end and transaction_time and transaction_time <= draft_grace_period_end:
                # Players added within 3 days of draft are keeper eligible (unless later dropped)
                grace_period_adds.update(added_players)
                print(f"  Grace period add: {list(added_players)} at {datetime.fromtimestamp(transaction_time / 1000)}")
            else:
                # Players added after grace period are NOT keeper eligible
                ineligible_players.update(added_players)

    # All dropped players are ineligible, even if they were grace period adds
    ineligible_players.update(dropped_players)

    # Remove grace period adds from ineligible players ONLY if they weren't dropped
    grace_period_adds_still_rostered = grace_period_adds - dropped_players
    ineligible_players -= grace_period_adds_still_rostered

    print(f"\nFound {len(grace_period_adds_still_rostered)} players added during 3-day grace period and still rostered (keeper eligible)")
    if grace_period_adds - grace_period_adds_still_rostered:
        print(f"Found {len(grace_period_adds - grace_period_adds_still_rostered)} players added during grace period but later dropped (NOT keeper eligible)")
    print(f"Found {len(ineligible_players)} total players that are NOT keeper eligible (dropped or added after grace period)")
    
    roster_list = []
    
    for roster in rosters_data:
        owner_id = roster.get('owner_id')
        roster_id = roster.get('roster_id')
        
        # Get owner info
        owner_info = user_lookup.get(owner_id, {})
        username = owner_info.get('username', 'Unknown')
        team_name = owner_info.get('team_name', '')
        
        # Get all players on this roster
        players = roster.get('players', [])
        starters = roster.get('starters', [])
        
        for player_id in players:
            player_info = player_lookup.get(player_id, {})
            
            is_keeper_eligible = 'No' if player_id in ineligible_players else 'Yes'
            draft_cost = draft_costs.get(player_id, 0)

            # Calculate keeper costs for next 3 years
            multi_year_costs = calculate_multi_year_keeper_costs(draft_cost, years=3)
            keeper_cost_year1 = multi_year_costs[0]
            keeper_cost_year2 = multi_year_costs[1]
            keeper_cost_year3 = multi_year_costs[2]

            roster_list.append({
                'roster_id': roster_id,
                'owner_id': owner_id,
                'username': username,
                'team_name': team_name,
                'player_id': player_id,
                'full_name': player_info.get('full_name', 'Unknown'),
                'first_name': player_info.get('first_name', ''),
                'last_name': player_info.get('last_name', ''),
                'position': player_info.get('position', ''),
                'team': player_info.get('team', ''),
                'number': player_info.get('number', ''),
                'status': player_info.get('status', ''),
                'injury_status': player_info.get('injury_status', ''),
                'is_starter': 'Yes' if player_id in starters else 'No',
                'wins': roster.get('settings', {}).get('wins', 0),
                'losses': roster.get('settings', {}).get('losses', 0),
                'ties': roster.get('settings', {}).get('ties', 0),
                'fpts': roster.get('settings', {}).get('fpts', 0),
                'keeper_eligible': is_keeper_eligible,
                'draft_cost': draft_cost,
                'keeper_cost_year1': keeper_cost_year1,
                'keeper_cost_year2': keeper_cost_year2,
                'keeper_cost_year3': keeper_cost_year3
            })
    
    return pd.DataFrame(roster_list)

def main():
    # Fetch league info
    league_info = fetch_league_info(LEAGUE_ID)
    
    # Fetch rosters
    rosters_data = fetch_league_rosters(LEAGUE_ID)
    
    # Fetch users
    users_data = fetch_league_users(LEAGUE_ID)
    
    if not rosters_data:
        print("Failed to fetch roster data")
        return
    
    # Fetch all transactions to track dropped players
    all_transactions = []
    for week in range(1, 19):  # NFL regular season weeks
        transactions = fetch_transactions(LEAGUE_ID, week)
        all_transactions.extend(transactions)
    
    print(f"\nFetched transactions from all weeks, total: {len(all_transactions)}")
    
    # Find the most recent player CSV file or use a default name
    player_files = glob.glob("sleeper_players_*.csv")
    if player_files:
        # Get the most recent file
        player_file = max(player_files, key=os.path.getctime)
        print(f"Using player file: {player_file}")
    else:
        player_file = "sleeper_players.csv"
        print(f"Looking for default player file: {player_file}")
    
    # Load player data
    players_df = load_player_data(player_file)
    
    if players_df is None:
        print("Cannot proceed without player data")
        return
    
    # Fetch draft costs and draft start time
    draft_costs, draft_start_time = fetch_draft_data(LEAGUE_ID)
    if not draft_costs:
        print("Failed to fetch draft data")
        return

    # Create roster dataframe with joined player names and keeper eligibility
    roster_df = create_roster_dataframe(rosters_data, users_data, players_df, all_transactions, draft_costs, draft_start_time)
    
    if roster_df is None or roster_df.empty:
        print("No roster data to save")
        return
    
    # Create output directory structure
    output_base_dir = "rosters_output"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_folder = os.path.join(output_base_dir, f"run_{timestamp}")

    # Create directories if they don't exist
    os.makedirs(run_folder, exist_ok=True)

    # Generate filename
    filename = os.path.join(run_folder, f"league_rosters_{LEAGUE_ID}_{timestamp}.csv")

    # Save to CSV
    roster_df.to_csv(filename, index=False)
    print(f"\nSuccessfully saved roster data to {filename}")
    print(f"Total players across all rosters: {len(roster_df)}")
    
    # Print summary with keeper costs
    print("\n=== Roster Summary ===")
    
    # Calculate summary statistics
    summary = roster_df.groupby(['username', 'team_name']).agg({
        'player_id': 'count',
        'keeper_eligible': lambda x: (x == 'Yes').sum()
    }).reset_index()
    summary.columns = ['username', 'team_name', 'total_players', 'keeper_eligible_players']
    
    # Calculate total keeper costs per team for all three years
    keeper_costs = roster_df[roster_df['keeper_eligible'] == 'Yes'].groupby(['username']).agg({
        'keeper_cost_year1': 'sum',
        'keeper_cost_year2': 'sum',
        'keeper_cost_year3': 'sum'
    }).reset_index()
    keeper_costs.columns = ['username', '2026_Contract', '2027_Contract', '2028_Contract']

    # Merge the summaries
    summary = summary.merge(keeper_costs, on='username', how='left')
    summary['2026_Contract'] = summary['2026_Contract'].fillna(0).astype(int)
    summary['2027_Contract'] = summary['2027_Contract'].fillna(0).astype(int)
    summary['2028_Contract'] = summary['2028_Contract'].fillna(0).astype(int)

    # Reorder columns for better readability
    summary = summary[['username', 'team_name', 'total_players', 'keeper_eligible_players', '2026_Contract', '2027_Contract', '2028_Contract']]
    print(summary.to_string(index=False))

    # Print keeper-eligible players and their costs
    print("\n=== Keeper-Eligible Players (3-Year Costs) ===")
    keepers = roster_df[roster_df['keeper_eligible'] == 'Yes'].sort_values(['username', 'keeper_cost_year1'], ascending=[True, False])
    keeper_summary = keepers[['username', 'full_name', 'position', 'draft_cost', 'keeper_cost_year1', 'keeper_cost_year2', 'keeper_cost_year3']]
    print(keeper_summary.to_string(index=False))

if __name__ == "__main__":
    main()