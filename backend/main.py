from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware # Which websites sends request to this server
from fastapi.staticfiles import StaticFiles # Used to serve static assets like html,css,js ,images
import os #handles file path
from backend.database import init_db
from backend.api.router import api_router

#Every request from the server passes through this FastAPI Web server


app = FastAPI(title="PPE Detection API") #Creates the application

#By default web browser blocks a webpage running on a address from making request to a server running on another
#This is known as same origin policy
#Cross-Origin Resource Sharing eliminates this restriction
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Accept requests from any website (In production, it would be specific)
    allow_credentials=True,
    allow_methods=["*"],  # Allows any HTTP request like POST, GET, etc.
    allow_headers=["*"], #Allow any custom headers ( client and the server pass some additional information with a message in a request or response)
)

# Ensure upload and processed directories exist
for path in ["backend/data/raw", "backend/data/processed"]:
    if not os.path.exists(path):
        os.makedirs(path)

app.mount("/processed", StaticFiles(directory="backend/data/processed"), name="processed")
#This tells that any url starting with /processed should serve raw files from the uploads folder
#This allows browser to load the video after inferencing and display it.

#A decorator used to extend or change behaviour of a function
#It tells to run the startup function once when server is started and before any requests
@app.on_event("startup")
def startup():
    init_db()

# Include modular API routes
app.include_router(api_router)

# Mount the frontend directory at the root (must be declared after all API routes)
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
