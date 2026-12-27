"""Apprend, à partir des réponses, quels mots annoncent un vrai besoin et lesquels rassurent. Sans LLM ni modèle à télécharger.
Une petite régression corrige l'avis des mots choisis au départ : là où ils ont raison, elle n'a rien à apprendre."""
import re

import numpy as np
from veille import contient, simple

DEPART, FREIN, MAX = 2.0, 1.0, 400                  # confiance dans les mots choisis ; prudence de l'apprentissage ; mots retenus au plus
VIDES = set("a au aux avec bonjour bonsoir c ce ces cette cordialement d dans de des du elle en est et eu il ils j je l la le les leur lui ma madame mais me mes messieurs moi mon monsieur n nos notre nous on ou par pour qu que qui s sa se ses si son sont sur t ta te tes toi ton tu un une vos votre vous y".split())


def morceaux(texte):
    """Mots et paires de mots, ramenés à leur début : « bloqué » et « bloquée » comptent ensemble ; « plus bloqué » reste à part."""
    L = [m[:6] for m in re.findall(r"[a-z0-9]+", simple(texte)) if m not in VIDES][:200]
    return set(L) | {f"{a} {b}" for a, b in zip(L, L[1:])}


def _depart(texte, mots):
    return DEPART if contient(texte, mots) else -DEPART


def apprendre(exemples, mots):
    """exemples : [(texte, vrai besoin, poids)] -> {morceau: poids}, positif s'il annonce un besoin"""
    vus, fois = {}, {}
    for t, v, q in exemples:                        # un message répété compte trois fois au plus
        vus[(t, v)] = min(3.0, vus.get((t, v), 0) + q)
        fois[(t, v)] = min(3, fois.get((t, v), 0) + 1)
    if not vus:
        return {}
    M = [morceaux(t) for t, _ in vus]
    compte = {}
    for m, n in zip(M, fois.values()):
        for k in m:
            compte[k] = compte.get(k, 0) + n
    V = sorted((k for k, n in compte.items() if n >= 2), key=lambda k: (-compte[k], k))[:MAX]
    if not V:
        return {}
    X = np.array([[k in m for k in V] for m in M], float)
    Y, Q = np.array([v for _, v in vus], float), np.array(list(vus.values()), float)
    D, w = np.array([_depart(t, mots) for t, _ in vus]), np.zeros(len(V))
    pas = 1 / (FREIN + 0.25 * (Q[:, None] * X * X.sum(1, keepdims=True)).sum(0).max())
    for _ in range(400):
        P = 1 / (1 + np.exp(-(D + X @ w)))
        w -= pas * (X.T @ (Q * (P - Y)) + FREIN * w)
    return {k: round(float(z), 3) for k, z in zip(V, w) if abs(z) > 0.05}


def niveau(texte, mots, W):
    s = sum(W.get(k, 0) for k in morceaux(texte)) if W else 0
    if not s:
        return float(contient(texte, mots))
    return float(np.clip(0.5 + (_depart(texte, mots) + s) / (2 * DEPART), 0, 1))
