# CUBI V26 Help capability inventory - 2026-12-04

Generated from `docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv` (the 974-topic ledger).
One line per Help topic, grouped by chapter and section, with its coverage class and verdict so a
design match can start from the Help document and not from the shipped menus.

## Counts

| class | topics |
| --- | --- |
| AUDITED_ROW | 201 |
| AREA_REVIEWED | 709 |
| OUT_OF_SCOPE | 64 |
| NOT_AUDITED | 0 |

| environment | topics |
| --- | --- |
| ENGINEERING | 909 |
| ENTERPRISE | 43 |
| INFORMATIONAL | 13 |
| OTHER_PRODUCT | 9 |

Verdict vocabulary: MATCH = Help procedure reproduced with code/test evidence; PARTIAL = present but the named part is missing; GAP = no contract; DOCUMENTED_DIVERGENCE = a recorded product decision. AREA_REVIEWED means a committed behaviour spec exercises the area but no row names the exact procedure.

## Engineering capabilities (chapter by section)

### 2 Getting Started

**Workspace Basics**

- Workspace Basics (p.30) - area-tested
- Symbols (p.30) - area-tested
- Using main windows (p.33) - area-tested
- Using Hint Help (p.35) - area-tested
- Using the Status Bar and Layout Options bar (p.35) - area-tested
- Display window details (p.36) - area-tested
- Tile windows horizontally or vertically (p.36) - area-tested
- Wizards (p.37) - GAP
- Navigate wizards (p.37) - GAP
- Select and assign information (p.37) - PARTIAL
- Use shortcut menus (p.38) - area-tested
- Select multiple items (p.38) - area-tested
- Quickly enter the same text in multiple table rows (p.38) - GAP
- Copy and paste a range of cells (p.39) - area-tested
- Using the HTML editor (p.41) - GAP
- Using Hot Keys (p.42) - area-tested
- Using Shortcut Keys (p.45) - area-tested

**Working with Toolbars and Menus**

- Working with Toolbars and Menus (p.47) - area-tested
- Reset toolbars and menus to factory defaults (p.47) - area-tested
- Customizing Toolbars (p.47) - area-tested
- Customizing toolbars (p.47) - area-tested
- Show or hide toolbars (p.47) - area-tested
- Show or hide toolbar icons (p.48) - area-tested
- Move toolbars (p.48) - area-tested
- Move toolbar icons (p.49) - area-tested
- Lock toolbars in position (p.49) - area-tested
- Delete icons from toolbars (p.50) - area-tested
- Set toolbar display options (p.50) - area-tested
- Customize a toolbar icon (p.50) - area-tested
- Create a custom toolbar (p.51) - command-verified (all rows clean)
- Customizing Menus (p.52) - area-tested
- Customizing menus (p.52) - area-tested
- Change the display order of menus (p.52) - GAP
- Move menu commands (p.52) - GAP
- Delete menus and menu commands (p.53) - GAP
- Customize a menu command (p.53) - area-tested
- Create a custom menu (p.54) - GAP
- Menu, Toolbar, and Icon Reference (p.54) - area-tested
- Menu bar (p.54) - area-tested
- File Menu (p.55) - PARTIAL
- Edit Menu (p.57) - PARTIAL
- View Menu (p.60) - PARTIAL
- Project Menu (p.64) - area-tested
- Enterprise Menu (p.66) - PARTIAL
- Tools Menu (p.70) - PARTIAL
- Admin Menu (P6 Professional Only) (p.73) - PARTIAL
- Help Menu (p.74) - PARTIAL
- Action Toolbar (p.75) - area-tested
- Administrator Toolbar (P6 Professional Only) (p.76) - area-tested
- Assign Toolbar (p.77) - area-tested
- Bottom Layout Toolbar (p.78) - area-tested
- Dictionaries Toolbar (p.79) - area-tested
- Display Toolbar (p.81) - area-tested
- Edit Toolbar (p.86) - area-tested
- Enterprise Toolbar (p.89) - area-tested
- Find Toolbar (p.91) - area-tested
- Layout Toolbar (p.92) - area-tested
- Move Toolbar (p.95) - area-tested
- Print Toolbar (p.95) - area-tested
- Project Toolbar (p.96) - area-tested
- Reports Toolbar (p.99) - area-tested
- Standard Toolbar (p.101) - area-tested
- Tools Toolbar (p.102) - area-tested
- Top Layout Toolbar (p.107) - area-tested

**Setting User Preferences**

- Setting User Preferences (p.108) - area-tested
- Define user preferences (p.108) - area-tested
- Define how to display time information (p.109) - area-tested
- Specify a format for dates (p.110) - area-tested
- Select a view currency (p.110) - area-tested
- Specify a format for currency (p.110) - area-tested
- Define how to display codes (p.111) - area-tested
- Enter email settings (p.111) - GAP
- Set wizard options (p.111) - GAP
- Change my password (p.112) - MATCH
- Set startup options (p.113) - GAP
- Select startup filters (p.114) - area-tested
- Load resource summary data at startup (p.114) - area-tested
- Select calculation options for resource and role assignments (p.114) - area-tested

**Working with Projects**

- Working with Projects (p.115) - area-tested
- Projects (p.115) - command-verified (all rows clean)
- Create a project (p.115) - area-tested
- Open a project (p.116) - command-verified (has blocked or gap rows)
- Specify a default project (p.117) - area-tested
- Define a what-if project (p.117) - area-tested
- Commit data to the database (p.117) - PARTIAL
- Refresh data (p.117) - command-verified (all rows clean)
- Copy and paste a project (p.117) - area-tested
- Close a project (p.118) - area-tested
- Delete a project (p.118) - area-tested

### 3 Structuring Projects

**Setting up and starting to work with the EPS**

- Setting up and starting to work with the EPS (p.123) - area-tested
- Enterprise Project Structure overview (p.123) - area-tested
- Defining the Enterprise Project Structure (p.123) - area-tested
- Set up the EPS structure (p.124) - area-tested
- Add a project to the EPS hierarchy (p.124) - area-tested
- Show or hide details in the EPS hierarchy (p.125) - area-tested
- Delete an EPS node or project (p.125) - area-tested
- Copy an EPS node or project (p.125) - area-tested

**Defining the WBS**

- Defining the WBS (p.126) - area-tested
- Work Breakdown Structure (p.126) - PARTIAL
- Using a WBS for top-down planning (p.126) - area-tested
- Using weighted milestones in the work breakdown structure (p.127) - area-tested
- WBS status types (p.127) - area-tested
- View the WBS (p.127) - area-tested
- Display work breakdown structure details (p.128) - area-tested
- Add a WBS element (p.128) - area-tested
- Edit a work breakdown structure element (p.128) - PARTIAL
- Assign WBS weighted milestones (p.128) - area-tested
- Determine a WBS element's status (p.129) - area-tested
- Change the work breakdown structure chart display (p.129) - PARTIAL
- Change the work breakdown structure table display (p.130) - MATCH
- Move around the WBS chart (p.130) - area-tested
- Copy and paste a work breakdown structure element (p.130) - area-tested
- Cut and paste a work breakdown structure element (p.131) - area-tested
- Define earned value settings for a specific work breakdown structure element (p.131) - area-tested
- Delete a work breakdown structure element (p.131) - MATCH

**Working with and defining the OBS**

- Working with and defining the OBS (p.132) - area-tested
- Organizational breakdown structure (OBS) overview (p.132) - area-tested
- Setting up the OBS (p.132) - area-tested
- View the OBS (p.132) - area-tested
- OBS security (p.133) - area-tested
- Add an OBS element (p.133) - area-tested
- Assign an OBS element to a WBS element (p.134) - area-tested
- Edit an OBS element (p.134) - area-tested
- Copy and paste an OBS element (p.134) - area-tested
- Cut and paste an OBS element (p.134) - area-tested
- Delete an OBS element (p.135) - area-tested
- View the OBS chart display (p.135) - area-tested
- Change the OBS chart display (p.135) - area-tested
- Move around the OBS chart (p.135) - area-tested
- Change the OBS chart information (p.136) - area-tested
- Assign responsibility for an issue (p.136) - area-tested
- Assign responsibility for threshold-generated issues (p.136) - area-tested

**Defining Project, Resource, and Activity Codes**

- Defining Project, Resource, and Activity Codes (p.137) - area-tested
- Project Codes (p.137) - command-verified (has blocked or gap rows)
- Project codes and values (p.137) - area-tested
- Create project codes (p.137) - area-tested
- Create project code values (p.138) - area-tested
- Assign project codes and values (p.138) - area-tested
- Edit project codes (p.138) - area-tested
- Edit project code values (p.139) - area-tested
- Delete project codes (p.139) - area-tested
- Delete project code values (p.139) - area-tested
- Resource Codes (p.139) - command-verified (has blocked or gap rows)
- Resource codes (p.139) - command-verified (has blocked or gap rows)
- Create resource codes (p.140) - area-tested
- Create resource code values (p.140) - area-tested
- Assign resource codes and values (p.140) - area-tested
- Edit resource codes (p.141) - area-tested
- Edit resource code values (p.141) - area-tested
- Delete resource codes (p.141) - area-tested
- Delete resource code values (p.141) - area-tested
- Role Codes (p.142) - area-tested
- Role codes (p.142) - area-tested
- Create role codes (p.142) - area-tested
- Create role code values (p.142) - area-tested
- Assign role codes and values (p.143) - area-tested
- Edit role codes (p.143) - area-tested
- Edit role code values (p.143) - area-tested
- Delete role codes (p.144) - area-tested
- Activity Codes (p.144) - command-verified (has partial rows)
- Activity codes and values (p.144) - PARTIAL
- Assign activity codes and values to activities (p.144) - MATCH
- Change activity code value assignments (p.145) - area-tested
- Remove activity codes and values from activities (p.145) - MATCH
- Defining Global Activity Codes and Values and Values Colors (p.145) - GAP
- Create global activity codes (p.145) - GAP
- Create global activity code values (p.146) - GAP
- Assign color to global activity code value (p.146) - GAP
- Edit global activity codes (p.147) - GAP
- Edit global activity code values (p.147) - GAP
- Edit color of global activity code value (p.147) - GAP
- Delete global activity codes (p.148) - GAP
- Delete global activity code values (p.148) - GAP
- Defining Project Activity Codes and Values and Values Colors (p.148) - area-tested
- Create project-level activity codes (p.149) - area-tested
- Create project-level activity code values (p.149) - area-tested
- Assign color to project-level activity code value (p.149) - area-tested
- Edit project-level activity codes (p.150) - area-tested
- Edit project-level activity code values (p.150) - area-tested
- Edit color of project-level activity code value (p.150) - area-tested
- Delete project activity codes (p.151) - area-tested
- Delete project-level activity code values (p.151) - area-tested
- Promote project-level activity codes and values (p.152) - area-tested
- Defining EPS-level Activity Codes and Values and Values Colors (p.152) - area-tested
- Create EPS-level activity codes (p.152) - area-tested
- Create EPS-level activity code values (p.152) - area-tested
- Assign color to EPS-level activity code value (p.153) - area-tested
- Edit EPS-level activity codes (p.153) - area-tested
- Edit EPS-level activity code values (p.154) - area-tested
- Edit color of EPS-level activity code value (p.154) - area-tested
- Delete EPS level activity codes (p.155) - area-tested
- Delete EPS level activity code values (p.155) - area-tested
- Promote EPS-level activity codes and values (p.155) - area-tested

**Defining Custom Fields**

- Defining Custom Fields (p.156) - PARTIAL
- User-defined fields (p.156) - command-verified (has partial rows)
- Define custom user fields (p.157) - area-tested
- Choosing data types for user-defined fields (p.158) - area-tested
- Indicator user-defined fields (p.158) - area-tested

**Defining Calendars**

- Defining Calendars (p.159) - area-tested
- Calendars (p.159) - command-verified (all rows clean)
- Defining default hours per time period in calendars (p.160) - area-tested
- Project Calendars (p.161) - area-tested
- Create a project calendar (p.161) - area-tested
- Edit a project calendar (p.162) - area-tested
- Delete a project calendar (p.163) - area-tested
- View project calendar assignments (p.163) - area-tested
- Global Calendars (p.164) - area-tested
- Create a global calendar (p.164) - area-tested
- Edit a global calendar (p.164) - area-tested
- Delete a global calendar (p.165) - area-tested
- Specify a default global calendar (p.165) - area-tested
- View global calendar assignments (p.166) - area-tested
- Resource Calendars (p.166) - area-tested
- Create a shared resource calendar (p.166) - area-tested
- Create a personal resource calendar (p.166) - area-tested
- Edit a resource calendar (p.167) - area-tested
- Edit your personal resource calendar (p.168) - area-tested
- Delete a resource calendar (p.169) - area-tested
- View resource calendar assignments (p.169) - area-tested
- Convert a shared resource calendar to a personal resource calendar (p.170) - area-tested
- Convert a personal resource calendar to a shared resource calendar (p.170) - area-tested

**Defining Resources and Roles**

- Defining Resources and Roles (p.170) - area-tested
- Resources (p.170) - command-verified (all rows clean)
- Resources (p.170) - command-verified (all rows clean)
- Add a resource (p.171) - area-tested
- Adding resources using a wizard (p.172) - area-tested
- View resources (p.173) - area-tested
- Define resource shifts (p.173) - area-tested
- Assign shared resource calendars to resources (p.173) - area-tested
- Create and assign a personal resource calendar (p.174) - area-tested
- Copy and paste a resource (p.174) - area-tested
- Cut and paste a resource (p.175) - area-tested
- Display resource details (p.175) - area-tested
- Edit resource information (p.175) - area-tested
- Delete a resource (p.176) - area-tested
- Enter comments about resources (p.177) - area-tested
- Specify the resource type for resources (p.177) - area-tested
- Specify the unit of measure for material resources (p.178) - area-tested
- Change Resources tab columns (p.178) - area-tested
- Specify how resources report hours (p.179) - area-tested
- Collaborate with resources and enter activity feedback (p.179) - area-tested
- Enter multiple resource prices over time (p.180) - area-tested
- Calculating cost when using multiple resource rates (p.181) - area-tested
- Roles (p.182) - command-verified (all rows clean)
- Roles (p.182) - command-verified (all rows clean)
- Add a role (p.182) - area-tested
- Change the proficiency of a role (p.183) - area-tested
- Define price/unit rates for roles over time (p.183) - area-tested
- Define role limits over time (p.184) - area-tested
- Assign roles to activities (p.184) - area-tested
- Assign roles to resources from the Resources window (p.185) - area-tested
- Assign roles to resources from the Roles dialog box (p.185) - area-tested
- Delete a role (p.185) - area-tested
- Remove roles from activities (p.186) - area-tested
- Remove roles from resources in the Resources window (p.186) - area-tested
- Remove roles from resources in the Roles dialog box (p.186) - area-tested
- View roles (p.186) - area-tested

**Defining Resource Curves**

- Defining Resource Curves (p.187) - area-tested
- Resource curves (p.187) - command-verified (has blocked or gap rows)
- Add a resource curve (p.188) - area-tested
- Delete a resource curve (p.188) - area-tested

### 4 Working with the EPS

**Managing projects using the EPS**

- Managing projects using the EPS (p.189) - area-tested

**Defining project details**

- Defining project details (p.189) - area-tested

**Enter project dates**

- Enter project dates (p.189) - area-tested

**Specify a fiscal start month**

- Specify a fiscal start month (p.189) - PARTIAL

**Set project resource options**

- Set project resource options (p.189) - area-tested

**Change a project name**

- Change a project name (p.189) - area-tested

**Change a project ID**

- Change a project ID (p.190) - area-tested

**Change the project leveling priority**

- Change the project leveling priority (p.190) - area-tested

**Change a project's status**

- Change a project's status (p.190) - area-tested

**Set activity ID options**

- Set activity ID options (p.191) - MATCH

**Set the default price for activities**

- Set the default price for activities (p.191) - GAP

**Set the default rate type for resource assignments**

- Set the default rate type for resource assignments (p.192) - area-tested

**Set the project default activity type**

- Set the project default activity type (p.192) - area-tested

**Set the project default activity duration type**

- Set the project default activity duration type (p.192) - area-tested

**Set the project default activity percent complete type**

- Set the project default activity percent complete type (p.193) - area-tested

**Set the project default activity calendar**

- Set the project default activity calendar (p.193) - area-tested

**Set the project default cost account**

- Set the project default cost account (p.193) - area-tested

**Set the float time for identifying critical activities**

- Set the float time for identifying critical activities (p.194) - area-tested

### 5 Developing Projects

**Adding Activities to a Project**

- Adding Activities to a Project (p.195) - area-tested
- Activities (p.195) - command-verified (all rows clean)
- Activity types (p.195) - MATCH
- Activity dates (p.196) - PARTIAL
- Synchronizing activity duration, units, and resource units/time (p.198) - area-tested
- Define general activity information (p.199) - PARTIAL
- Add activities in the Activity Table (p.199) - MATCH
- Add activities in the Activity Network (p.199) - area-tested
- Adding activities using a wizard (p.200) - GAP
- Define activity types (p.200) - PARTIAL
- Define activity duration types (p.200) - MATCH
- Define activity percent complete types (p.201) - PARTIAL
- Assign a calendar to an activity (p.201) - area-tested
- Change an activity's work breakdown structure assignment (p.202) - area-tested
- Enter activity durations (p.202) - PARTIAL
- Enter activity start and finish dates (p.203) - PARTIAL
- Enter a physical percent complete for activities (p.204) - PARTIAL
- Enter unit information for resource assignments (p.204) - area-tested
- Enter cost information for resource assignments (p.205) - area-tested
- Delete an activity (p.206) - MATCH
- Dissolve an activity (p.206) - GAP
- Define milestones (p.207) - area-tested
- View activity float values (p.207) - area-tested
- View activity summaries (p.208) - MATCH
- Copy and paste activities in the Activity Table (p.208) - area-tested
- Copy and paste activities in the Activity Network (p.208) - area-tested
- Cut and paste activities in the Activity Table (p.209) - area-tested
- Cut and paste activities in the Activity Network (p.209) - area-tested
- Renumber activity IDs in the Activity Table (p.210) - GAP

**Linking Activities with Relationships**

- Linking Activities with Relationships (p.211) - area-tested
- Relationships (p.211) - area-tested
- Adding relationships between activities (p.211) - area-tested
- Add predecessor relationships (p.212) - area-tested
- Add successor relationships (p.212) - area-tested
- Create relationships in the Gantt Chart (p.213) - area-tested
- Create relationships in the Activity Network (p.214) - area-tested
- Change predecessor relationships (p.214) - area-tested
- Change successor relationships (p.214) - area-tested
- Edit relationships in the Gantt Chart (p.215) - area-tested
- Edit relationships in the Activity Network (p.215) - area-tested
- Change Predecessors tab columns (p.215) - area-tested
- Change Successors tab columns (p.216) - area-tested
- Delete relationships in the Gantt Chart (p.216) - area-tested
- Delete relationships in the Activity Network (p.216) - area-tested
- Remove predecessor relationships (p.216) - area-tested
- Remove successor relationships (p.217) - area-tested
- Viewing activity relationships (p.217) - area-tested
- View activity relationships in the Activity Table (p.217) - area-tested
- View activity relationships in Activity Details (p.217) - area-tested
- View activity relationships in the Gantt Chart (p.218) - area-tested
- View activity relationships in the Activity Network (p.218) - area-tested
- View activity relationships in Trace logic (p.218) - area-tested

**Assigning Resources and Roles to Activities**

- Assigning Resources and Roles to Activities (p.219) - area-tested
- Assign resources to activities (p.219) - area-tested
- Assign resources to activities by role (p.219) - area-tested
- Associate a primary resource with an activity (p.219) - area-tested
- Remove resources from activities (p.220) - area-tested
- Replace resources assigned to activities (p.220) - area-tested
- Assign a rate type to a resource assignment (p.221) - area-tested
- Choose the rate source for an assignment (p.222) - area-tested
- Change the resource's role assignments for an activity (p.223) - area-tested
- Recalculate resource and role assignment costs (p.223) - area-tested
- Assign roles to activities (p.224) - area-tested

**Assigning Resource Curves**

- Assigning Resource Curves (p.224) - area-tested
- Assign a curve to a resource or role assignment (p.224) - area-tested
- Remove a curve from a resource or role assignment (p.225) - area-tested

**Manually Planning Future Period Assignments**

- Manually Planning Future Period Assignments (p.225) - area-tested
- Future period bucket planning (p.225) - PARTIAL
- Future period bucket planning FAQ (p.227) - PARTIAL
- General questions - Future period bucket planning FAQ (p.227) - PARTIAL
- Troubleshooting - Future period bucket planning FAQ (p.228) - PARTIAL
- Getting Started - Future period bucket planning FAQ (p.234) - PARTIAL
- Application settings - Future period bucket planning FAQ (p.235) - GAP
- Entering and editing data in future period buckets - Future period bucket planning FAQ (p.236) - GAP
- Deleting, copying, and pasting future period bucket data - Future period bucket planning FAQ (p.239) - area-tested
- Updating projects - Future period bucket planning FAQ (p.240) - area-tested
- Adding, deleting, or replacing assignments - Future period bucket planning FAQ (p.242) - area-tested
- Importing and exporting data - Future period bucket planning FAQ (p.243) - area-tested
- Miscellaneous - Future period bucket planning FAQ (p.244) - PARTIAL
- Create a future period bucket planning layout (p.245) - area-tested
- Manually enter future period assignment values (p.246) - area-tested
- How do user preference settings affect manual future period planning? (p.248) - area-tested
- Here are some other considerations - Export projects to a Microsoft Project file (p.249) - area-tested
- How - Select calculation options for resource and role assignments topic (p.249) - area-tested

**Adding Expenses and Entering Cost Information for Activities**

- Adding Expenses and Entering Cost Information for Activities (p.250) - area-tested
- Expenses (p.250) - command-verified (all rows clean)
- Expenses (p.250) - command-verified (all rows clean)
- Add expenses (p.250) - area-tested
- Add expenses from the Activities window (p.250) - area-tested
- Change expenses tab columns (p.251) - area-tested
- Assign an expense category (p.252) - area-tested
- Assign expense categories from the Activities window (p.252) - area-tested
- Specify an accrual type for an expense (p.252) - area-tested
- Enter cost information for expenses (p.252) - area-tested
- Change an expense's activity assignment (p.253) - area-tested
- Copy and paste expenses (p.253) - area-tested
- Cut and paste expenses (p.253) - area-tested
- Delete expenses (p.253) - area-tested
- Delete expenses from the Activities window (p.254) - area-tested
- Change the expense categories display (p.254) - area-tested
- Cost Accounts (p.254) - command-verified (has partial rows)
- Cost accounts (p.254) - command-verified (has partial rows)
- Create a cost account hierarchy (p.254) - area-tested
- Edit a cost account (p.255) - area-tested
- Delete a cost account (p.255) - area-tested
- Copy and paste cost accounts (p.255) - area-tested
- Cut and paste cost accounts (p.255) - area-tested
- Set the project default cost account (p.256) - area-tested

**Adding Activity Steps**

- Adding Activity Steps (p.256) - area-tested
- Activity steps (p.256) - area-tested
- Add steps to activities (p.257) - area-tested
- Update activity steps (p.258) - area-tested
- Add weights to steps (p.258) - area-tested
- Remove steps from activities (p.259) - area-tested
- Creating and Assigning Activity Step Templates (p.259) - GAP
- Activity step templates (p.259) - command-verified (has blocked or gap rows)
- Create activity step templates manually (p.260) - GAP
- Convert steps into an activity step template (p.260) - area-tested
- Assign activity step templates to activities (p.261) - GAP

**Assigning Notebooks to Activities**

- Assigning Notebooks to Activities (p.261) - area-tested
- Assign notebooks to activities (p.261) - area-tested
- Remove notebooks from activities (p.262) - area-tested

### 6 Managing Projects

**Budgeting**

- Budgeting (p.263) - area-tested
- Establishing budgets (p.263) - area-tested
- Tracking and analyzing budgets (p.263) - area-tested
- Establish budgets (p.263) - area-tested
- Enter budget changes (p.264) - area-tested
- Define funding sources (p.264) - PARTIAL
- Assign funding sources (p.264) - PARTIAL
- Enter monthly spending amounts (p.265) - GAP
- View budget and spending plan totals (p.265) - area-tested
- Compare budgets and variances (p.265) - area-tested
- Print budget reports (p.266) - area-tested

**Creating Baselines**

- Creating Baselines (p.266) - area-tested
- Baselines (p.266) - area-tested
- Create a baseline (p.267) - area-tested
- Create a baseline type (p.268) - area-tested
- Assign a baseline type (p.268) - area-tested
- Assign baselines to projects (p.268) - area-tested
- Copy a baseline (p.268) - area-tested
- Update a baseline (p.269) - area-tested
- Modify a baseline manually (p.272) - area-tested
- Delete a baseline (p.273) - area-tested

**Updating Projects**

- Updating Projects (p.273) - area-tested
- Updating the schedule (p.273) - area-tested
- Update progress for all activities (p.274) - area-tested
- Update progress for individual activities (p.274) - area-tested
- Progress Spotlight (p.275) - command-verified (has blocked or gap rows)
- Update progress for spotlighted activities (p.276) - area-tested
- Highlight activities for updating (p.276) - GAP
- Update progress for the project (p.277) - area-tested
- Remove progress from an activity (p.277) - area-tested
- Suspend or resume an activity's progress (p.278) - area-tested
- Apply actuals (p.278) - command-verified (has blocked or gap rows)
- Earned Value (p.279) - area-tested
- Calculating earned value using resource curves or manual future period buckets (p.280) - area-tested
- Updating progress (p.280) - area-tested

**Creating and Using Reflections**

- Creating and Using Reflections (p.281) - GAP
- What is a reflection (p.281) - GAP
- Creating and using reflections (p.281) - GAP
- Create a Reflection (p.281) - GAP
- Printing a reflection difference report (p.282) - GAP
- Merging a Reflection with the Source project (p.283) - area-tested
- Frequently asked questions about reflections (p.286) - GAP

**Scheduling Projects**

- Scheduling Projects (p.287) - area-tested
- Scheduling projects (p.287) - area-tested
- Scheduling "nondriving" resource assignments (p.288) - area-tested
- Types of constraints (p.288) - MATCH
- Using the data date (p.289) - area-tested
- Define critical activities (p.290) - area-tested
- Shortening the critical path (p.290) - area-tested
- Analyzing the schedule using multiple critical float paths (p.291) - area-tested
- Calculate multiple float paths (p.292) - area-tested
- Showing activity critical paths (p.293) - area-tested
- Schedule a project (p.294) - area-tested
- Schedule a project automatically (p.295) - area-tested
- Enter activity constraints (p.295) - MATCH
- Change the data date (p.296) - area-tested
- Choose a calendar for relationship lag (p.296) - area-tested

**Checking Schedules**

- Checking Schedules (p.296) - command-verified (has blocked or gap rows)
- Checking schedules (p.296) - command-verified (has blocked or gap rows)
- Check a schedule (p.298) - command-verified (has blocked or gap rows)

**Leveling Resources**

- Leveling Resources (p.298) - command-verified (has blocked or gap rows)
- Leveling resources (p.298) - command-verified (has blocked or gap rows)
- Leveling priority definitions (p.299) - area-tested
- Specify leveling priorities (p.300) - area-tested
- Level resources (p.300) - command-verified (has blocked or gap rows)
- Level selected resources (p.301) - area-tested
- Limit resource leveling (p.301) - area-tested
- Level resources automatically (p.302) - area-tested
- Leveling resources on Task, Resource Dependent, and WBS summary activities (p.302) - area-tested

**Adding and Assigning Issues**

- Adding and Assigning Issues (p.302) - area-tested
- Issues (p.302) - command-verified (all rows clean)
- Add an issue (p.303) - area-tested
- Assign responsibility for an issue (p.303) - area-tested
- Assign a tracking layout to an issue (p.303) - area-tested
- Assign an issue to a resource (p.304) - area-tested
- Assign an issue to an activity (p.304) - area-tested
- Change an issue's status (p.304) - area-tested
- Track the duration of an issue (p.304) - area-tested
- Delete an issue (p.305) - area-tested
- Send Email about an issue (p.305) - area-tested
- View or add to an issue's history (p.305) - area-tested
- Use the issue navigator (p.305) - area-tested

**Adding and Assigning Thresholds**

- Adding and Assigning Thresholds (p.306) - area-tested
- Thresholds (p.306) - command-verified (all rows clean)
- Threshold parameter definitions (p.306) - area-tested
- Add a threshold (p.307) - area-tested
- Assign responsibility for threshold-generated issues (p.308) - area-tested
- Assign a tracking layout to a threshold (p.308) - area-tested
- Monitor a threshold (p.308) - command-verified (all rows clean)
- Delete a threshold (p.309) - area-tested
- Disable or enable a threshold (p.309) - area-tested
- View threshold issue details (p.309) - area-tested
- Delete a threshold issue (p.310) - area-tested

**Adding and Assigning Risks (P6 Professional Only)**

- Adding and Assigning Risks (P6 Professional Only) (p.310) - area-tested
- Risks (P6 Professional Only) (p.310) - command-verified (all rows clean)
- Creating Risks (P6 Professional Only) (p.312) - area-tested
- Assigning a risk to an activity (P6 Professional Only) (p.314) - area-tested
- Responding to a risk (P6 Professional Only) (p.315) - area-tested
- Deleting a risk (P6 Professional Only) (p.315) - area-tested
- Modifying a risk (P6 Professional Only) (p.315) - area-tested
- Removing risk assignments from activities (P6 Professional Only) (p.316) - area-tested

**Adding and Assigning Work Products and Documents**

- Adding and Assigning Work Products and Documents (p.316) - area-tested
- Work Products and Documents (p.316) - command-verified (all rows clean)
- View a project's document library (p.317) - area-tested
- Add a work product or document record (p.317) - area-tested
- Assign a document status or category (p.317) - area-tested
- Specify work product and document location references (p.318) - area-tested
- Identify a document as a work product (p.318) - area-tested
- Identify a work product or document as a deliverable (p.318) - area-tested
- Display work product and document details in the WPs and Docs window (p.318) - area-tested
- Display work product and document details in the Work Breakdown Structure window (p.318) - area-tested
- Assign work products and documents from the WPs and Docs window (p.319) - area-tested
- Assign work products and documents to an activity from the Activities window (p.319) - area-tested
- Assign work products and documents to a WBS element from the Work Breakdown Structure window (p.320) - area-tested
- Remove work product and document assignments from the WPs and Docs window (p.320) - area-tested
- Remove work product and document assignments from the Activities window (p.320) - area-tested
- Remove work product and document assignments in the Work Breakdown Structure window (p.321) - area-tested
- Open a work product or document from the Work Products and Documents window (p.321) - area-tested
- Open a work product or document from the Activities window (p.322) - area-tested
- Open a work product or document from the Work Breakdown Structure window (p.322) - area-tested
- Delete work product or document records (p.323) - area-tested
- Display work product and document details in the Activities window (p.323) - area-tested

### 7 Customizing Activity Layouts

**Overview**

- Overview (p.324) - MATCH
- Open a layout (p.324) - area-tested
- Open two layouts side-by-side (p.324) - area-tested
- Create a new activity layout (p.324) - area-tested
- Save a layout in the Activities or Resource Assignments window (p.325) - area-tested
- Save a layout in the Projects or Work Breakdown Structure window (p.325) - area-tested
- Save a layout as a project layout (p.325) - area-tested
- Delete a layout (p.326) - area-tested
- Expand or contract the visible area of a timescaled layout (p.327) - area-tested
- Zoom in and out of a timescaled layout (p.327) - area-tested
- Change the display timeperiod for a timescaled layout (p.327) - area-tested
- Customize Activity Details (p.328) - command-verified (all rows clean)
- Add line numbers (p.328) - MATCH

**Activity Table**

- Activity Table (p.329) - MATCH
- The Activity Table (p.329) - MATCH
- Define Activity Table columns (p.329) - area-tested
- Customize activity column titles (p.330) - area-tested
- Change activity information in the Activity Table (p.331) - PARTIAL
- Sort activity information in the Activity Table (p.331) - area-tested
- Change group row fonts and colors (p.331) - area-tested
- Change Activity Table font, color, and row height (p.331) - area-tested

**Gantt Chart**

- Gantt Chart (p.332) - area-tested
- The Gantt Chart (p.332) - area-tested
- Display the Gantt Chart (p.332) - area-tested
- Change a layout's timescale format (p.332) - area-tested
- Move around a Gantt Chart (p.333) - area-tested
- Add a bar to the Gantt Chart (p.334) - area-tested
- Change a bar in the Gantt Chart (p.334) - area-tested
- Apply Gantt Chart settings from another layout (p.335) - area-tested
- Position a bar in the Gantt Chart (p.335) - area-tested
- Change the background lines in the Gantt Chart (p.335) - area-tested
- Show or hide the Gantt Chart legend (p.336) - area-tested
- Show or hide relationship lines in the Gantt Chart (p.336) - area-tested
- Customize the data date line (p.336) - area-tested
- Change a Gantt Chart bar's filter - under Gantt Chart (p.337) - area-tested
- Change a Gantt Chart bar's label - under Gantt Chart (p.337) - area-tested
- Change a Gantt Chart bar's settings (p.337) - area-tested
- Change a Gantt Chart bar's style - under Gantt Chart (p.337) - area-tested
- Change a Gantt Chart bar's timescale - under Gantt Chart (p.338) - area-tested
- Move to a specific activity in the Gantt Chart (p.338) - area-tested
- Change an activity's start and finish dates in the Gantt Chart (p.338) - area-tested
- Delete a bar from the Gantt Chart (p.339) - area-tested
- Change an activity's duration in the Gantt Chart (p.339) - area-tested
- Add a curtain attachment in a Gantt Chart (p.339) - area-tested
- Hide a curtain attachment in a Gantt Chart (p.340) - area-tested
- Add a text attachment to a Gantt Chart (p.340) - area-tested
- Remove a text attachment from a Gantt Chart (p.341) - area-tested
- Attach notebook items to bars in a Gantt Chart (p.341) - area-tested
- Hide all curtain attachments in the Gantt Chart (p.341) - area-tested
- Delete a curtain attachment from a Gantt Chart (p.342) - area-tested
- Display all curtain attachments in the Gantt Chart (p.342) - area-tested
- Apply a Progress Line to the Gantt Chart (p.342) - area-tested

**Activity Network**

- Activity Network (p.343) - area-tested
- Activity Network (p.343) - area-tested
- Display the Activity Network (p.344) - area-tested
- Apply Activity Network settings from another layout (p.344) - area-tested
- Move around in the Activity Network (p.345) - area-tested
- Customize the Activity Network layout (p.345) - area-tested
- Reorganize the Activity Network layout (p.345) - area-tested
- View Activity Network Activity Details (p.346) - area-tested
- Customize the activity box layout (p.346) - area-tested
- Change activity box fonts and colors (p.346) - GAP
- Select the activity box layout (p.347) - area-tested
- Save and Open an Activity Network Layout (p.347) - area-tested

**Trace Logic**

- Trace Logic (p.347) - command-verified (all rows clean)
- Trace Logic (p.347) - command-verified (all rows clean)
- Display Trace Logic (p.348) - area-tested
- Move around in Trace Logic (p.348) - area-tested
- Set Trace Logic preferences (p.348) - area-tested

**Activity Usage and Resource Usage Profiles**

- Activity Usage and Resource Usage Profiles (p.348) - area-tested
- Activity Usage Profile (p.348) - command-verified (all rows clean)
- The Activity Usage Profile (p.348) - command-verified (all rows clean)
- Display the Activity Usage Profile (p.350) - area-tested
- Define the Activity Usage Profile (p.350) - area-tested
- Show or hide the profile legend in the histogram (p.351) - area-tested
- Resource Usage Profile (p.351) - command-verified (has partial rows)
- The Resource Usage Profile (p.351) - command-verified (has partial rows)
- Display the Resource Usage Profile (p.353) - area-tested
- Define the Resource Usage Profile (p.354) - area-tested
- Define the Resource Usage Profile - Regular Histogram (p.354) - area-tested
- Define the Resource Usage Profile - Stacked Histogram (p.355) - area-tested
- View a profile of resource allocation across all projects (p.356) - area-tested
- View a profile of resource allocation for a specific project (p.357) - area-tested
- Show or hide resource limits in the Resource Usage Profile (p.358) - area-tested
- Show or hide resource overallocation in the Resource Usage Profile (p.358) - area-tested
- Show or hide resource availability in the Resource Usage Profile (p.358) - area-tested
- Show or hide overtime information in the Resource Usage Profile (p.359) - area-tested
- Filter activities according to the Resource Usage Profile (p.359) - area-tested
- Show or hide the profile legend (p.360) - area-tested

**Activity Usage and Resource Usage Spreadsheets**

- Activity Usage and Resource Usage Spreadsheets (p.360) - area-tested
- Activity Usage Spreadsheet (p.360) - command-verified (all rows clean)
- The Activity Usage Spreadsheet (p.360) - command-verified (all rows clean)
- Display the Activity Usage Spreadsheet (p.361) - area-tested
- Customize Activity Usage Spreadsheet columns (p.361) - area-tested
- Select Activity Usage Spreadsheet fields (p.362) - area-tested
- Resource Usage Spreadsheet (p.363) - command-verified (has partial rows)
- The Resource Usage Spreadsheet (p.363) - command-verified (has partial rows)
- Display the Resource Usage Spreadsheet (p.365) - area-tested
- Display roles in the Resource Usage Spreadsheet (p.366) - area-tested
- Select resources or roles for the Resource Usage Spreadsheet (p.366) - area-tested
- View a spreadsheet of resource allocation across all projects (p.366) - area-tested
- View a spreadsheet of resource allocation for a specific project (p.367) - area-tested
- View a spreadsheet of resource overallocation across all projects (p.367) - area-tested
- Filter activities according to the Resource Usage Spreadsheet (p.367) - area-tested
- Customize Resource Usage Spreadsheet columns (p.368) - area-tested
- Select Resource Usage Spreadsheet fields (p.369) - area-tested
- Resize the panes of the Resource Usage Spreadsheet (p.369) - area-tested
- Group and sort Resource Usage Spreadsheet columns in the Activities window (p.369) - area-tested
- Group and sort Resource Usage Spreadsheet columns in the Resource Assignments window (p.369) - area-tested
- Copy and paste resource spreadsheet data to Microsoft Excel (p.370) - area-tested
- Copy and paste data from Microsoft Excel into P6 Professional (p.370) - area-tested

### 8 Tracking Projects

**Overview**

- Overview (p.372) - MATCH
- Tracking (p.372) - command-verified (all rows clean)
- Tracking layouts (p.372) - command-verified (has blocked or gap rows)
- Open a tracking layout (p.373) - area-tested
- Types of tracking layouts (p.373) - area-tested
- Share a layout with other users (p.373) - area-tested
- Save a tracking layout (p.374) - area-tested
- Export a tracking layout (p.374) - area-tested
- Import a tracking layout (p.374) - area-tested
- Delete a tracking layout (p.374) - area-tested
- Expand all information in a tracking layout (p.374) - area-tested
- Collapse all information in a tracking layout (p.374) - area-tested
- Hide or show the bottom window in a tracking layout (p.375) - area-tested
- Hide or show the top window in a tracking layout (p.375) - area-tested
- Hide or show the left columns in a tracking layout (p.375) - area-tested
- Change the table font, color, and row height used in a tracking layout (p.375) - area-tested
- Define columns for a tracking layout (p.375) - area-tested
- Modify a column's title, width, and alignment (p.376) - area-tested
- Filter a tracking layout (p.377) - area-tested
- Group and sort a tracking layout using standard settings (p.377) - area-tested
- Group and sort a tracking layout using custom settings (p.378) - area-tested
- Zoom in and out of a timescaled layout (p.379) - area-tested
- Expand or contract the visible area of a timescaled tracking layout (p.379) - area-tested
- Change the display timeperiod for a timescaled tracking layout (p.379) - area-tested

**Project Table**

- Project Table (p.379) - area-tested
- Project Table layouts (p.379) - area-tested
- Create a Project Table (p.380) - area-tested
- Customize a Project Table (p.380) - area-tested

**Project Bar Chart**

- Project Bar Chart (p.380) - area-tested
- Project Bar Charts (p.381) - area-tested
- Create a Project Bar Chart (p.381) - area-tested
- Customize a Project Bar Chart (p.381) - area-tested
- Specify Project Bar Chart data and display options (p.381) - area-tested
- View bar details in a Project Bar Chart (p.382) - area-tested

**Project Gantt/Profile and Resource Analysis**

- Project Gantt/Profile and Resource Analysis (p.382) - area-tested
- Project Gantt/Profiles (p.382) - area-tested
- Resource Analysis layouts (p.382) - area-tested
- Using Resource Analysis forecasting to dynamically level resources (p.383) - area-tested
- Resource Explorer window (p.383) - area-tested
- Specify how resources are listed in the Resource Explorer window (p.384) - area-tested
- Create a Project Gantt/Profile (p.384) - area-tested
- Display project data as a profile or spreadsheet (p.385) - area-tested
- Customize a Project Gantt/Profile (p.385) - area-tested
- Create a Resource Analysis tracking layout (p.385) - area-tested
- Display resource data as a profile or spreadsheet (p.386) - area-tested
- Customize a Resource Analysis layout (p.386) - area-tested
- Group and sort resources in the Resource Explorer window (p.387) - area-tested
- Filter resources in the Resource Explorer window (p.388) - area-tested
- Working with the Gantt Chart (p.388) - area-tested
- Specify Gantt Chart bar data and display options (p.388) - area-tested
- Add or modify a Gantt Chart bar filter (p.389) - area-tested
- Assign a filter to a Gantt Chart bar (p.389) - area-tested
- Change a Gantt Chart bar's timescale (p.390) - area-tested
- Change a Gantt Chart bar's label (p.390) - area-tested
- Change a Gantt Chart bar's style (p.390) - area-tested
- Change a Gantt Chart's background lines (p.391) - area-tested
- Customize the data date line (p.391) - area-tested
- Show or hide a Gantt Chart's legend (p.391) - area-tested
- Delete a bar from a Gantt Chart (p.392) - area-tested
- Working with the Profile and Spreadsheet (p.392) - area-tested
- Select spreadsheet data fields (p.392) - area-tested
- Modify a spreadsheet field title in a tracking layout (p.393) - area-tested
- Show or hide resource availability in a profile (p.393) - area-tested
- Show or hide resource limits and overallocation in a profile (p.394) - area-tested
- Show or hide resource overtime in a profile (p.394) - area-tested
- Display past period actuals in a profile (p.394) - area-tested
- Dynamically level resources (p.395) - area-tested
- Change a profile's background lines (p.396) - area-tested
- Show or hide a profile legend (p.396) - area-tested
- Specify a project profile's data, filter, and display options (p.396) - area-tested
- Specify a resource profile's data and display options for a regular histogram (p.398) - area-tested
- Specify a resource profile's data and display options for a stacked histogram (p.399) - area-tested
- Why are some spreadsheet cells gray? (p.401) - area-tested

### 9 Grouping, Filtering, and Summarizing Data

**Grouping and Sorting**

- Grouping and Sorting (p.403) - command-verified (all rows clean)
- Grouping activities by field (p.403) - area-tested
- Grouping by hierarchy (p.403) - area-tested
- Grouping activities by WBS path (p.403) - area-tested
- Sorting (p.404) - area-tested
- Setting Page Breaks by Group Band (p.404) - area-tested
- Group activities by field (p.405) - area-tested
- Group activities by hierarchy (p.406) - area-tested
- Group activities by WBS path (p.406) - area-tested
- Sort activities (p.407) - area-tested
- Remove activity groupings (p.407) - area-tested
- Format grouping bands (p.407) - area-tested
- Set Page Breaks by Group Band (p.407) - area-tested
- Show or hide empty title bands (p.408) - PARTIAL
- Show field titles in grouping bands (p.408) - area-tested
- Group and sort resource assignments (p.408) - area-tested

**Filtering**

- Filtering (p.409) - command-verified (all rows clean)
- Filtering data (p.409) - area-tested
- Default filter criteria (p.409) - area-tested
- Create a filter (p.410) - area-tested
- Apply a filter (p.411) - area-tested
- Combine filters (p.412) - area-tested
- Change a Gantt Chart bar's filter (p.412) - area-tested
- Create a lookahead filter (p.412) - area-tested
- Filter by project status (p.413) - area-tested
- Remove filters (p.413) - area-tested
- Delete filters (p.414) - area-tested

**Summarizing**

- Summarizing (p.414) - area-tested
- Summarizing activity data (p.414) - area-tested
- How data is summarized (p.414) - area-tested
- Collapse or expand grouped data (p.417) - area-tested
- Collapse or expand all groups in a layout (p.417) - area-tested
- Show a grand total (p.417) - MATCH
- Display summary data when grouping (p.418) - area-tested

### 11 Tools

**Launching External Applications**

- Launching External Applications (p.424) - GAP
- Open external applications from the Tools menu (p.424) - GAP

**Approvals (P6 EPPM Only)**

- Assigning a project manager delegate for timesheets (p.429) - area-tested
- Assigning a resource manager delegate for timesheets (p.429) - area-tested
- Status Updates overview (p.429) - area-tested
- Approving or rejecting status updates (p.430) - area-tested
- Overriding status updates (p.430) - area-tested
- Putting status updates on hold (p.431) - area-tested
- Viewing the update history of an activity (p.431) - area-tested

**Summary Service**

- Summary Service (p.431) - PARTIAL
- Viewing summary project information (p.431) - area-tested
- Rolling up data with the summary service (p.432) - GAP
- Set a project's summarization options (p.432) - area-tested
- Set global summarization options (P6 Professional Only) (p.432) - area-tested
- Summarize project data (p.433) - area-tested
- Select a baseline for summarization (p.434) - area-tested

**Job Services (P6 Professional Only)**

- Job Services (P6 Professional Only) (p.434) - command-verified (has blocked or gap rows)
- Automating processes with Job Services (P6 Professional Only) (p.434) - PARTIAL
- Configure a job service (P6 Professional Only) (p.435) - GAP

**Global Change**

- Global Change (p.437) - command-verified (has blocked or gap rows)
- Global change (p.437) - command-verified (has blocked or gap rows)
- Global change conditions (p.438) - GAP
- Change data globally (p.439) - GAP
- Add an If statement (p.440) - GAP
- Add Then and Else statements (p.441) - GAP
- Edit a statement (p.441) - GAP
- Rearrange Global change statements (p.442) - GAP
- Cut, copy, or paste a statement (p.442) - area-tested
- Search for blank fields (p.442) - GAP
- Preview Global Change in a report (p.442) - GAP
- Delete a statement (p.443) - GAP
- Combine text fields (p.443) - GAP
- Copy and paste a specification (p.443) - area-tested
- Delete a specification (p.443) - GAP
- Export a Global Change specification (p.444) - area-tested
- Global change functions (p.444) - GAP
- Import a Global Change specification (p.444) - area-tested
- Operators and valid calculations (p.444) - GAP
- Use arithmetic with Global change (p.445) - GAP
- Use date arithmetic (p.445) - GAP
- Assign a day of the week to a date (p.445) - GAP

**Store Period Performance**

- Store Period Performance (p.446) - command-verified (has partial rows)
- Store Period Performance (p.446) - command-verified (has partial rows)
- Post actual amounts for a period (p.446) - area-tested
- Edit past period actual data (p.447) - area-tested
- View past period actual data in spreadsheets (p.448) - area-tested

**Auto-Reorganization**

- Auto-Reorganization (p.449) - GAP
- Reorganizing window data automatically (p.449) - area-tested
- Enable or disable auto-reorganization (p.450) - GAP

**Performing Top-down Estimation (P6 Professional Only)**

- Performing Top-down Estimation (P6 Professional Only) (p.450) - GAP
- Performing top-down estimations using prior experience (P6 Professional Only) (p.451) - GAP
- Performing top-down estimations using function points (P6 Professional Only) (p.451) - GAP
- Applying Saved Top-Down Estimations To a Project (P6 Professional Only) (p.452) - area-tested

**Project Checker**

- Project Checker (p.452) - area-tested
- Project Checker (p.452) - area-tested
- Running the Project Checker (p.453) - area-tested
- Viewing the project checker report (p.454) - area-tested

### 12 Administration

**Managing Personal Information in P6 Professional**

- Cookies Usage in P6 Professional (p.455) - area-tested
- Configuring Consent Notices (P6 Professional Only) (p.456) - GAP
- Auditing Consent Notices (P6 Professional Only) (p.457) - GAP

**Defining Administrative Preferences (P6 Professional Only)**

- Defining Administrative Preferences (P6 Professional Only) (p.457) - area-tested
- Administrative preferences (P6 Professional Only) (p.457) - area-tested
- Define invalid file types for upload (P6 Professional Only) (p.457) - GAP
- Define Clickable Websites (p.458) - GAP
- Change the global code separator (P6 Professional Only) (p.459) - GAP
- Set the week start day (P6 Professional Only) (p.459) - GAP
- Set a default activity duration (P6 Professional Only) (p.459) - GAP
- Define maximum hierarchy levels (P6 Professional Only) (p.460) - area-tested
- Define maximum project activity codes (P6 Professional Only) (p.460) - area-tested
- Define maximum baselines (P6 Professional Only) (p.460) - area-tested
- Define maximum ID lengths (P6 Professional Only) (p.460) - GAP
- Set default workhours (P6 Professional Only) (p.460) - PARTIAL
- Set abbreviations for displaying time (P6 Professional Only) (p.461) - GAP
- Define default earned value settings (P6 Professional Only) (p.461) - area-tested
- Set global summarization options (P6 Professional Only) (p.461) - area-tested
- Set the Online Help location (P6 Professional Only) (p.462) - GAP

**Setting the Industry Type**

- Setting the Industry Type (p.463) - GAP

**Defining Administrative Categories (P6 Professional Only)**

- Defining Administrative Categories (P6 Professional Only) (p.465) - PARTIAL
- Administrative categories (P6 Professional Only) (p.465) - PARTIAL
- Baseline Types (P6 Professional Only) (p.466) - area-tested
- Create a baseline type (p.466) - area-tested
- Edit a baseline type (P6 Professional Only) (p.466) - area-tested
- Delete a baseline type (P6 Professional Only) (p.466) - area-tested
- Expense Categories (P6 Professional Only) (p.466) - area-tested
- Create expense categories (P6 Professional Only) (p.467) - area-tested
- Rename expense categories (P6 Professional Only) (p.467) - area-tested
- Delete expense categories (P6 Professional Only) (p.467) - area-tested
- WBS Category (P6 Professional Only) (p.467) - area-tested
- Edit the WBS category (P6 Professional Only) (p.467) - area-tested
- Create WBS category values (P6 Professional Only) (p.468) - area-tested
- Assign WBS Category values (P6 Professional Only) (p.468) - area-tested
- Change WBS category values (P6 Professional Only) (p.468) - area-tested
- Delete WBS category values (P6 Professional Only) (p.468) - area-tested
- Document Categories (P6 Professional Only) (p.469) - area-tested
- Create document categories (P6 Professional Only) (p.469) - area-tested
- Rename document categories (P6 Professional Only) (p.469) - area-tested
- Delete document categories (P6 Professional Only) (p.469) - area-tested
- Document Statuses (P6 Professional Only) (p.469) - area-tested
- Create a document status (P6 Professional Only) (p.469) - area-tested
- Change document status names (P6 Professional Only) (p.470) - area-tested
- Delete a document status (P6 Professional Only) (p.470) - area-tested
- Risk Categories (P6 Professional Only) (p.470) - area-tested
- Create risk categories (P6 Professional Only) (p.470) - area-tested
- Edit risk categories (P6 Professional Only) (p.471) - area-tested
- Delete risk categories (P6 Professional Only) (p.471) - area-tested
- Notebook Topics (P6 Professional Only) (p.471) - area-tested
- Create notebooks (P6 Professional Only) (p.471) - area-tested
- Change notebook names (P6 Professional Only) (p.472) - area-tested
- Delete notebooks (P6 Professional Only) (p.472) - area-tested
- Units of Measure (P6 Professional Only) (p.472) - PARTIAL
- Define the units of measure for material resources (P6 Professional Only) (p.472) - area-tested
- Delete Units of Measure (P6 Professional Only) (p.473) - GAP

**Defining Currencies (P6 Professional Only)**

- Defining Currencies (P6 Professional Only) (p.473) - PARTIAL
- Currencies (P6 Professional Only) (p.473) - command-verified (has blocked or gap rows)
- Add a view currency (P6 Professional Only) (p.473) - GAP
- Define a base currency (P6 Professional Only) (p.474) - PARTIAL

**Managing Financial Periods (P6 Professional Only)**

- Managing Financial Periods (P6 Professional Only) (p.474) - PARTIAL
- Financial Periods (P6 Professional Only) (p.474) - command-verified (all rows clean)
- Create a financial period calendar (P6 Professional Only) (p.475) - area-tested
- Create a financial period (P6 Professional Only) (p.476) - MATCH
- Create a batch of financial periods (P6 Professional Only) (p.477) - GAP
- Delete a financial period (P6 Professional Only) (p.478) - GAP

**Managing User Security (P6 Professional Only)**

- Managing User Security (P6 Professional Only) (p.478) - area-tested
- Users (P6 Professional Only) (p.478) - command-verified (has blocked or gap rows)
- Setting up user security (P6 Professional Only) (p.479) - area-tested
- Module access (P6 Professional Only) (p.480) - PARTIAL
- Security profiles (p.480) - command-verified (has blocked or gap rows)
- Global profiles (p.481) - area-tested
- Global Privilege Definitions (P6 Professional Only) (p.482) - PARTIAL
- Project profiles (p.487) - area-tested
- Project Privilege Definitions (P6 Professional Only) (p.488) - area-tested
- Add new users (P6 Professional Only) (p.493) - area-tested
- List number of users having access to P6 Professional (P6 Professional Only) (p.494) - area-tested
- Change user security profiles (P6 Professional Only) (p.494) - area-tested
- Change user passwords (P6 Professional Only) (p.495) - area-tested
- Enable or disable user access to P6 Professional (P6 Professional Only) (p.495) - area-tested
- Remove users (P6 Professional Only) (p.496) - area-tested
- Create global profiles (P6 Professional Only) (p.496) - area-tested
- Assign global profiles (P6 Professional Only) (p.496) - area-tested
- Change global profiles (P6 Professional Only) (p.496) - area-tested
- Delete global profiles (P6 Professional Only) (p.496) - area-tested
- Create project profiles (P6 Professional Only) (p.497) - area-tested
- Assign project profiles (P6 Professional Only) (p.497) - area-tested
- Change project profiles (P6 Professional Only) (p.498) - area-tested
- Delete project profiles (P6 Professional Only) (p.498) - area-tested

**Managing Resource Security (P6 Professional Only)**

- Managing Resource Security (P6 Professional Only) (p.498) - area-tested
- Introduction to Resource Security (p.498) - area-tested
- Implementing Resource Security (P6 Professional Only) (p.500) - area-tested
- Enable Resource Security (P6 Professional Only) (p.500) - area-tested
- Disable Resource Security (P6 Professional Only) (p.501) - area-tested
- Displaying Resource Access Information (P6 Professional Only) (p.502) - area-tested
- Change Resource Security (P6 Professional Only) (p.502) - area-tested

**Managing EPS-level Activity Code Security (P6 Professional Only)**

- Managing EPS-level Activity Code Security (P6 Professional Only) (p.502) - area-tested
- Set up security for EPS-level activity codes (P6 Professional Only) (p.502) - area-tested
- Global and project privileges for EPS-level activity code security (P6 Professional Only) (p.503) - area-tested

### 13 Reference

**Working with remote projects**

- Working with remote projects (p.504) - area-tested
- Managing remote projects (p.504) - area-tested
- Check out a project to XML (p.504) - area-tested
- Check out a project to P6 Pro Local Database (p.505) - area-tested
- View the check-out status of a project (p.505) - area-tested
- Modify check in update options for an XML file (p.506) - area-tested
- Check in a project from XML (p.506) - area-tested
- Check in a project from P6 Pro Local Database (p.507) - area-tested

**Working with multiple projects**

- Working with multiple projects (p.507) - area-tested
- Single-project mode versus multiproject mode (p.507) - area-tested
- Details on how project elements are handled in multiproject mode (p.508) - area-tested

**Moving EPS-level activity codes**

- Moving EPS-level activity codes (p.519) - area-tested

**Using Undo**

- Using Undo (p.520) - PARTIAL

## Outside Engineering (excluded by named rule)

| topic | chapter | rule |
| --- | --- | --- |
| Using the P6 Professional Help | 1 Welcome | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Introducing P6 Professional | 1 Welcome | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| P6 Professional Cloud Connect | 1 Welcome | ENTERPRISE: Cloud Connect synchronises the local client with P6 EPPM / Oracle Cloud; the server side is governed by the P6 EPPM v26 Help (AGENTS.md) |
| About P6 Professional Standalone | 1 Welcome | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| About Consent Notices | 2 Getting Started | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Viewing Your PI Data in P6 Professional | 2 Getting Started | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Sharing your feedback with us | 2 Getting Started | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Publish Toolbar | 2 Getting Started | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Using Portfolios | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Portfolios | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Create a portfolio | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Add projects to a portfolio | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Add users to a portfolio | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Remove projects from a portfolio | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Change a portfolio name | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Change the current portfolio | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Delete a portfolio | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| View portfolio details | 2 Getting Started | ENTERPRISE: portfolio analysis is an EPPM concept; Engineering has no portfolio store |
| Having a discussion with team members | 3 Structuring Projects | ENTERPRISE: Team Member is the P6 EPPM web role |
| Change an activity's cost breakdown structure assignment (P6 EPPM Only) | 5 Developing Projects | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Designating an activity owner (P6 EPPM Only) | 5 Developing Projects | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Using Reflection projects and Activity Owner features to collect and review activity status (P6 EPPM Only) | 6 Managing Projects | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Project Web Site Publisher | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Publishing activity and tracking layouts | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Publish projects as Web sites | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Publish activity and tracking layouts on a Project Website | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Publish reports on a Project Website | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Customize a Project Website | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Publish Activity layouts | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Publish tracking layouts | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Remove activity or tracking layouts from a Project Web site | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Remove reports from a Project Website | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| Delete a Project Website scheme | 10 Publishing Project Web sites | ENTERPRISE: publishing to P6 EPPM Project Web Analytics/Views; the CUBI deployment exposes no publishing target |
| P6 Visualizer | 11 Tools | OTHER_PRODUCT: P6 Visualizer is a separate Oracle reporting application installed alongside P6; no Engineering surface drives it |
| P6 Visualizer overview | 11 Tools | OTHER_PRODUCT: P6 Visualizer is a separate Oracle reporting application installed alongside P6; no Engineering surface drives it |
| Launching P6 Visualizer from P6 Professional | 11 Tools | OTHER_PRODUCT: P6 Visualizer is a separate Oracle reporting application installed alongside P6; no Engineering surface drives it |
| Approvals (P6 EPPM Only) | 11 Tools | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Timesheets overview | 11 Tools | ENTERPRISE: the Approvals section is marked (P6 EPPM Only); timesheets and discussions are EPPM Team Member workflows |
| Approving or rejecting timesheets | 11 Tools | ENTERPRISE: the Approvals section is marked (P6 EPPM Only); timesheets and discussions are EPPM Team Member workflows |
| Adding notes to a timesheet | 11 Tools | ENTERPRISE: timesheets are an EPPM Team Member approval workflow; CUBI Engineering has no timesheet surface |
| Participating in discussions | 11 Tools | ENTERPRISE: the Approvals section is marked (P6 EPPM Only); timesheets and discussions are EPPM Team Member workflows |
| Managing Personal Information in P6 Professional | 12 Administration | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| About Consent Notices | 12 Administration | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| About Personal Information | 12 Administration | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Your Responsibilities | 12 Administration | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Personal Information (PI) Data in P6 Professional | 12 Administration | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Set the Industry Type (P6 EPPM Only) | 12 Administration | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Installing Local Copies of P6 Professional and Visualizer Help | 12 Administration | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |
| Working With Oracle Primavera Cloud (P6 EPPM Only) | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Exchanging data with Oracle Primavera Cloud using Primavera Gateway (P6 EPPM Only) | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Primavera Cache Service (P6 EPPM Only) | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Primavera.CacheService.exe | 13 Reference | OTHER_PRODUCT: the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it |
| Logging on and creating a local cache for Cloud | 13 Reference | OTHER_PRODUCT: the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it |
| Synchronizing the Local Cache and Cloud Connect Database | 13 Reference | ENTERPRISE: Cloud Connect synchronises the local client with P6 EPPM / Oracle Cloud; the server side is governed by the P6 EPPM v26 Help (AGENTS.md) |
| Viewing the synchronization log | 13 Reference | OTHER_PRODUCT: the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it |
| Working offline | 13 Reference | OTHER_PRODUCT: the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it |
| Guidance and Best Practice for Working Offline | 13 Reference | OTHER_PRODUCT: the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it |
| Operations that are Not Cached for Cloud | 13 Reference | OTHER_PRODUCT: the Primavera Cache Service section is marked (P6 EPPM Only) and describes the P6 EPPM offline cache client; no Engineering surface implements it |
| Linking Primavera Unifier data (P6 EPPM only) | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Link a project with a Primavera Unifier Project (P6 EPPM Only) | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Exchanging data with Primavera Unifier using Schedule Sheet Integration | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Exchanging data with Primavera Unifier using Summary Sheet Integration | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Exchanging data with Primavera Unifier using Activity Sheet Integration | 13 Reference | ENTERPRISE: the Help line itself is marked (P6 EPPM Only) or names an EPPM-side integration, so the P6 EPPM v26 Help governs it (AGENTS.md) |
| Cookies Policy P6 Professional | 13 Reference | INFORMATIONAL: product-identity, privacy or Help-viewer prose; the section describes the document or Oracle's policies, not a command CUBI Engineering implements |

## Decisions needed

| # | decision | why it is yours |
| --- | --- | --- |
| 1 | ~~Supply the G57530-01 Administration Guide (84 pages) and re-run the indexer~~ **supplied 2026-12-04** (`docs/reference/help/administration-v26/`, SHA-256 `2d89d2f7…5465bac26`; re-audit in `CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`) | 24 Chapter 12 verdicts stay PARTIAL/GAP as **implementation** gaps against cited guide pages; none was promoted by the source arriving |
| 2 | Restore the canonical Preview URL and provide a global_admin session through the secure channel | checklist 4.1-4.6 and the sample project stay BLOCKED (sections 4 and 6) |
| 3 | Decide whether to build or formally diverge on Global Change (16 procedures) and Top-down Estimation (3) | both are absent; a design match cannot infer their scope without your decision |
| 4 | Decide build-vs-diverge for wizard framework, HTML editor, menu customization, reflections, external-app launcher and auto-reorganization | each is a whole surface with no contract today |
| 5 | Decide build-vs-diverge for activity step templates, funding/spending editors, future-period bucket editing and highlight-for-update | the storage or read side exists; only the editing surface is missing |
| 6 | Decide the UDF scope: Indicator data type, Activity Steps/Expenses/Issues/WP-Docs subject areas and field deletion | the definition editor ships; these parts have no registry contract |
| 7 | Decide the activity-code scope: global/EPS registers and value colours | project-scope definition ships; the row stays PARTIAL |
| 8 | Decide whether in-cell editing (Fill Down) and data-edit Undo are required | both are deliberately absent today; layout undo exists only |

## Traceability

- Per-topic code/test evidence and the missing part of every PARTIAL: `help-topic-verdicts.tsv`.
- Command-level parity: `help-toolbar-parity.tsv` (139 rows), keyboard and context-menu matrices.
- Consolidated status and wave history: `CUBI_V26_ENVIRONMENT_HELP_PARITY_MATRIX_2026-12-04.md`.
