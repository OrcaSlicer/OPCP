// Command re2check validates regular expressions with Go's RE2 parser.
//
// It reads a JSON array of pattern strings from standard input and writes a JSON array
// with the parse error for each invalid pattern (null for a valid one).
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"regexp"
)

func main() {
	var patterns []string
	if err := json.NewDecoder(os.Stdin).Decode(&patterns); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
	errors := make([]*string, len(patterns))
	for i, pattern := range patterns {
		if _, err := regexp.Compile(pattern); err != nil {
			message := err.Error()
			errors[i] = &message
		}
	}
	if err := json.NewEncoder(os.Stdout).Encode(errors); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}
