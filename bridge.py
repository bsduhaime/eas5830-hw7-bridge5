from web3 import Web3
from web3.providers.rpc import HTTPProvider
from web3.middleware import ExtraDataToPOAMiddleware #Necessary for POA chains
from datetime import datetime
import json
import pandas as pd
import time

def connect_to(chain):
    if chain == 'source':  # The source contract chain is avax
        api_url = f"https://api.avax-test.network/ext/bc/C/rpc" #AVAX C-chain testnet

    if chain == 'destination':  # The destination contract chain is bsc
        api_url = f"https://data-seed-prebsc-1-s1.binance.org:8545/" #BSC testnet

    if chain in ['source','destination']:
        w3 = Web3(Web3.HTTPProvider(api_url))
        # inject the poa compatibility middleware to the innermost layer
        w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    return w3


def get_contract_info(chain, contract_info):
    """
        Load the contract_info file into a dictionary
        This function is used by the autograder and will likely be useful to you
    """
    try:
        with open(contract_info, 'r')  as f:
            contracts = json.load(f)
    except Exception as e:
        print( f"Failed to read contract info\nPlease contact your instructor\n{e}" )
        return 0
    return contracts[chain]



def scan_blocks(chain, contract_info="contract_info.json"):
    """
        chain - (string) should be either "source" or "destination"
        Scan the last 5 blocks of the source and destination chains
        Look for 'Deposit' events on the source chain and 'Unwrap' events on the destination chain
        When Deposit events are found on the source chain, call the 'wrap' function the destination chain
        When Unwrap events are found on the destination chain, call the 'withdraw' function on the source chain
    """

    # This is different from Bridge IV where chain was "avax" or "bsc"
    if chain not in ['source','destination']:
        print( f"Invalid chain: {chain}" )
        return 0

    src_w3 = connect_to("source")
    dest_w3 = connect_to("destination")

    pk = src_w3.to_checksum_address("0x429a256aeA60De9bCA25F36d44e683c1a9150dE9")
    sk = "0x4ae2822481df2d397c809946dc1f4dcf1389aafb8a7cfaea16e754e0441e88f1"

    src_contract_info = get_contract_info("source", contract_info)
    src_contract = src_w3.eth.contract(address=src_contract_info["address"], abi=src_contract_info["abi"])

    dest_contract_info = get_contract_info("destination", contract_info)
    dest_contract = dest_w3.eth.contract(address=dest_contract_info["address"], abi=dest_contract_info["abi"])

    latest_block_src = src_w3.eth.get_block_number()
    latest_block_dest = dest_w3.eth.get_block_number()

    src_chain_id = src_w3.eth.chain_id
    dest_chain_id = dest_w3.eth.chain_id

    if chain == 'source':
        events = src_contract.events.Deposit.get_logs(from_block=latest_block_src-30,to_block=latest_block_src)
        nonce =  dest_w3.eth.get_transaction_count(pk)
        for e in events:
            recipient = e.args['recipient']
            token = e.args['token']
            amount = e.args['amount']
            tx = dest_contract.functions.wrap(
                token, recipient, amount
            ).build_transaction({
                'from': pk,
                'chainId': dest_chain_id,
                'nonce': nonce
            })
            estimated_gas = dest_w3.eth.estimate_gas(tx)
            tx["gas"] = int(estimated_gas * 1.2)
            signed_tx = dest_w3.eth.account.sign_transaction(tx, private_key=sk)
            tx_hash = dest_w3.eth.send_raw_transaction(signed_tx.raw_transaction)
            nonce += 1
            time.sleep(0.2)

    if chain == 'destination':
        #print("polling events")
        #events = dest_contract.events.Unwrap.get_logs(from_block=latest_block_dest-5,to_block=latest_block_dest)
        events = []
        curr_block = latest_block_dest-30
        for b in range(latest_block_dest-30, latest_block_dest+1):
            block = dest_w3.eth.get_block(b, full_transactions=True)
            for tx in block.transactions:
                receipt = dest_w3.eth.get_transaction_receipt(tx["hash"])
                e = dest_contract.events.Unwrap().process_receipt(receipt)
                events.extend(e)
            time.sleep(0.2)
        #print("calculating nonce")
        nonce = src_w3.eth.get_transaction_count(pk)
        for e in events:
            recipient = e.args['to']
            token = e.args['underlying_token']
            amount = e.args['amount']
            tx = src_contract.functions.withdraw(
                token, recipient, amount
            ).build_transaction({
                'from': pk,
                'chainId': src_chain_id,
                'nonce': nonce
            })
            #print("estimating gas")
            estimated_gas = src_w3.eth.estimate_gas(tx)
            tx["gas"] = int(estimated_gas * 1.2)
            #print("signing transaction ")
            signed_tx = src_w3.eth.account.sign_transaction(tx, private_key=sk)
            #print("submitting transaction")
            tx_hash = src_w3.eth.send_raw_transaction(signed_tx.raw_transaction)
            nonce += 1
            time.sleep(0.2)
