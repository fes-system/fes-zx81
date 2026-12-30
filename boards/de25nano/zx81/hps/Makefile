PYTHON ?= python3
OUTPUT ?=
CLIENT_PROOF_ARGS ?=

.PHONY: sim test client-proof video-sim
sim:
	$(PYTHON) video_sim.py
	$(PYTHON) sim.py
test:
	$(PYTHON) -m unittest -v test_build test_client test_client_proof test_audio_clocks
client-proof:
	$(PYTHON) client_proof.py $(if $(OUTPUT),--output "$(OUTPUT)") $(CLIENT_PROOF_ARGS)

video-sim:
	$(PYTHON) video_sim.py $(if $(OUTPUT),--output "$(OUTPUT)")
