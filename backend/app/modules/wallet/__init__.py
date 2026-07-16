"""
Wallet module - spec §7 ("Wallet").

Contains: the Wallet/WalletTransaction models, the balance state-machine
(service.py), and the wallet + deposit/withdraw + mock-callback endpoints.
Deposits/withdrawals use `MockPaymentGateway` until a real gateway is
connected.
"""
