
The purpose of this project to to set up a local (for now) environment to test opencode with fastmcp.
## Phase 1 - Preparation

Create a basic development project for fastmcp (python) local - Build out agentic project for fastmcp development and exploration. This should include getting or creating necessary skills, artefacts and access tooling / instructions for documentation and other resources, 
use uv in the project folder to create a fresh venv - uv as the prefered manager - pip as a fallback

## Phase 2 - brainstorming, exploration and achievement setting

- Run a brainstorming session on project outcomes to flesh out and formulate approach and broad achievable,
- create an overarching skeleton plan with stages to match outcomes
- create individual stage planning starters as inputs / primers for deeper agentic planning sessions

Current Ideas to learn, understand and test fastmcp integration and capabilities (all local and from claude code unless specified):
- create our first fastmcp client - the example here - https://gofastmcp.com/docs/getting-started/welcome#llm-friendly-docs could be a good initial one.
- create an mcp that exposes a set of simple tools for a csv - search by name, count statistics, etc
	- it would be good to expose these as some common workflow patterns as well as individual tools for 'code mode' style calls
- explore local documentation options for fast mcp doco. This could be fetching / scraping all the pages in the existing web okf format and building an okf, or clone the fastmcp repo into a project and look at the documentation structure
- create a script that automatically turns an existing python libraries functions / methods (or subset of) into callable tools in an mcp - we should pick a simple library, (or create one), maybe in the same theme as the csv example above.
- create a fastmcp that tests the mcp proxy pattern,
- lazy load / tool discovery options
- explore the skills through fastmcp pattern
- explore and try fastmcp app capability for simple dashboards or similar - again we could use the csv theme from earlier, then a dash as a followon
- explore HIL capability - like user is prompted to allow toolcall from within the fastmcp framework
- step out of claude and test the mcp's in some separate opencode projects / sessions, with locally hosted llms.
	- we should look at both python and typescript fastmcp local deployments here.
	- it would be interesting to see if we could create fastmcp tools for some of opencodes builtin ts tools - like file write and read, etc. (maybe built from claude to use in opencode)

Stretch Ideas to Capture:
- having fastmcp call a decision model as a code mode gate, or tool call gate
- some logging options
- other capabilities worth exploring	

## Phase 3 - Implementation

These are the capabilities and integrations I want to explore, lets talk through each one and how we should stage it:
1. Create a basic development project for fastmcp (python) local as above,
2. 
	1. 
	2. explore and try creation patterns (programmatic and agentic) - 

Starting resources - 
- fastmcp documentation for agents https://gofastmcp.com/docs/getting-started/ai-assisted-development which includes:
	- This includes info about skills for authoring fastmcp capability
	- links to instructions for a fastmcp client for documentation lookup
	- an okf like index for the document suite as markdown