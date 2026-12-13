package main

import (
	"bufio"
	"context"
	"encoding/json"
	"os"
	"runtime/debug"

	tr "github.com/router-for-me/CLIProxyAPI/v8/sdk/translator"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/translator/builtin"
)

func version() string {
	info, ok := debug.ReadBuildInfo()
	if ok {
		for _, mod := range info.Deps {
			if mod.Path == "github.com/router-for-me/CLIProxyAPI/v8" && mod.Replace == nil {
				return mod.Version
			}
		}
	}
	os.Exit(1)
	return ""
}

// One process per request. Stdin carries the Responses body, effective Messages
// body, then individual Messages events. No provider client or HTTP listener.
func main() {
	scan := bufio.NewScanner(os.Stdin)
	scan.Buffer(nil, 32<<20)
	next := func() []byte {
		if !scan.Scan() {
			os.Exit(1)
		}
		return []byte(scan.Text())
	}
	original := next()
	var req struct{ Model string }
	if json.Unmarshal(original, &req) != nil {
		os.Exit(1)
	}
	registry := builtin.Registry()
	source, target := tr.FormatOpenAIResponse, tr.FormatClaude
	translated := registry.TranslateRequestEnvelope(context.Background(), source, target, tr.RequestEnvelope{
		Format: source, Model: req.Model, Body: original, Stream: true,
	})
	if translated.Err != nil || translated.Format != target {
		os.Exit(1)
	}
	enc := json.NewEncoder(os.Stdout)
	if enc.Encode(map[string]any{"version": version(), "body": json.RawMessage(translated.Body)}) != nil {
		os.Exit(1)
	}
	effective := next()
	var state any
	for scan.Scan() {
		events := registry.TranslateStream(context.Background(), target, source, req.Model,
			original, effective, append([]byte("data: "), scan.Bytes()...), &state)
		frames := make([]string, len(events))
		for i, event := range events {
			frames[i] = string(event)
		}
		if enc.Encode(frames) != nil {
			os.Exit(1)
		}
	}
	if scan.Err() != nil {
		os.Exit(1)
	}
}
