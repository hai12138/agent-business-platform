import { parentPort, workerData } from 'node:worker_threads'
import { verifySandbox } from './os-proof.mjs'

const proof = await verifySandbox(workerData?.python)
parentPort.postMessage(proof)
