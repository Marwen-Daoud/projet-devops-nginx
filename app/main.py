"""FastAPI application with simple math endpoints and a secured endpoint.

Application support du projet DevOps (TP2/TP3/TP4).
Ajout pour le projet Nginx : /whoami, qui renvoie l'identite de l'instance
qui a traite la requete. C'est ce qui permet de prouver visuellement la
repartition de charge entre les replicas.
"""
import os
import socket

from fastapi import FastAPI, HTTPException, Header

app = FastAPI()

# Identite de l'instance : nom du conteneur (docker compose) ou hostname.
INSTANCE_ID = os.getenv("INSTANCE_ID", socket.gethostname())


@app.get("/")
def read_root():
    """Return a message confirming the API works."""
    return {"message": "it works !"}


@app.get("/whoami")
def whoami():
    """Return which instance served this request (load-balancing proof)."""
    return {
        "instance": INSTANCE_ID,
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
    }


@app.get("/addition")
def add_numbers(a: int, b: int):
    """Return the sum of a and b."""
    return {"result a+b=": a + b, "developer": "Dev1"}


@app.post("/multiply")
def multiply_numbers(a: int, b: int):
    """Return the product of a and b."""
    return {"result a*b=": a * b, "developer": "Dev2"}


@app.post("/divide")
def divide_numbers(a: int, b: int):
    """Return a divided by b, or an error if b is zero."""
    if b == 0:
        return {"error": "Division by zero is not allowed"}
    return {"result a/b=": a / b, "developer": "Leader"}


@app.delete("/remove/{item_id}")
def delete_item(item_id: int):
    """Delete the item with the given id."""
    return {"message": f"Item {item_id} deleted successfully"}


@app.put("/update/{item_id}")
def update_item(item_id: int, name: str):
    """Update the name of the item with the given id."""
    return {"message": f"Item {item_id} updated successfully", "new_name": name}


@app.get("/soustraction")
def soustraction(a: int, b: int):
    """Return the subtraction of b from a."""
    return {"resultat": a - b}


@app.get("/secure")
async def secure_endpoint(api_key: str = Header(...)):
    """Return a welcome message only when the API key is correct."""
    if api_key != "mysecretkey":
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"message": "Welcome to the secure endpoint!"}
