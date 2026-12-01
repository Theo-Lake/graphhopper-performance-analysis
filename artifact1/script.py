import math
import json
from pathlib import Path
import requests
import random

PAIRS = Path("pairs.json")
URL = "http://172.23.9.254:8989"

def euclidean(a,b): 
    return math.dist(a,b)

# Create a random location, then another random location.
# calculate their euclidean distance, then check if its between 50 & 60 

# Make sure locations are usable by checking it in a request

# if not, delete, rinse and repeat, until 100.

# maybe check if it already exists? so there are no duplicates?

def create_pairs(count,array):
    while (count!= 0):
        (lat1,long1) = round(random.uniform(50.168246,51.718334),6),round(random.uniform(11.858526,15.097237),6)
        (lat2,long2) = round(random.uniform(50.168246,51.718334),6),round(random.uniform(11.858526,15.097237),6)
        
        #changing from degrees to km    
        lat_km = (lat2 - lat1) * 111
        mean_lat = math.radians((lat1 + lat2) / 2)
        long_km = (long2 - long1) * 111 * math.cos(mean_lat)     
        
        distance = euclidean((0, 0), (lat_km, long_km))
        
        if (50 < distance < 60):
            p1 = f"{lat1},{long1}"
            p2 = f"{lat2},{long2}"
            
            res1 = requests.get(URL + "/route", params= {"point" : [p1,p2], "profile": "car"}, timeout=10)
            res2 = requests.get(URL + "/route", params= {"point" : [p1,p2], "profile": "bike"}, timeout=10)
            if(res1.status_code == 200 and res2.status_code == 200):
                array.append((p1,p2))
                print(p1,p2)
                count -= 1
            else:
                print(f"-------------> Request Error! <-----------------\n{p1,p2}\n----------------------------------------------")

def main():
    i = 100
    pairs = []
    create_pairs(i,pairs)
    
    # Writing into pairs
    
    with open(PAIRS, "w") as f:
        json.dump(pairs, f, indent=2)

if __name__ == '__main__':
    main()


# Needed endpoints:

# GET/route

# GET/health

# GET/info 

# GET/nearest





