// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IERC20 {
    function transfer(address to, uint256 value) external returns (bool);
    function transferFrom(address from, address to, uint256 value) external returns (bool);
}

contract LexEscrow {
    enum Status {
        None,
        Active,
        Delivered,
        Resolved
    }

    struct Mandate {
        address buyer;
        address worker;
        uint256 amount;
        uint256 requiredCollateral;
        uint256 lockedCollateral;
        uint256 deadline;
        bytes32 deliverableHash;
        Status status;
    }

    IERC20 public immutable settlementToken;
    address public immutable arbiter;
    mapping(bytes32 => Mandate) public mandates;

    event MandateCreated(
        bytes32 indexed mandateId,
        address indexed buyer,
        address indexed worker,
        uint256 amount,
        uint256 requiredCollateral
    );
    event CollateralFunded(bytes32 indexed mandateId, uint256 amount);
    event DeliverableSubmitted(bytes32 indexed mandateId, bytes32 deliverableHash);
    event MandateSettled(bytes32 indexed mandateId, uint256 workerPayout);
    event DisputeResolved(
        bytes32 indexed mandateId,
        bytes32 indexed caseId,
        uint256 slashPercentage,
        uint256 plaintiffAward,
        uint256 defendantAward,
        string rulingHash
    );

    modifier onlyArbiter() {
        require(msg.sender == arbiter, "arbiter only");
        _;
    }

    constructor(address token, address arbiterAddress) {
        require(token != address(0) && arbiterAddress != address(0), "zero address");
        settlementToken = IERC20(token);
        arbiter = arbiterAddress;
    }

    function createMandate(
        bytes32 mandateId,
        address worker,
        uint256 amountUSDC,
        uint256 collateralUSDC,
        uint256 deadline
    ) external {
        require(mandates[mandateId].status == Status.None, "mandate exists");
        require(worker != address(0) && amountUSDC > 0, "invalid mandate");
        require(deadline > block.timestamp, "invalid deadline");
        require(
            settlementToken.transferFrom(msg.sender, address(this), amountUSDC),
            "buyer funding failed"
        );

        mandates[mandateId] = Mandate({
            buyer: msg.sender,
            worker: worker,
            amount: amountUSDC,
            requiredCollateral: collateralUSDC,
            lockedCollateral: 0,
            deadline: deadline,
            deliverableHash: bytes32(0),
            status: Status.Active
        });
        emit MandateCreated(mandateId, msg.sender, worker, amountUSDC, collateralUSDC);
    }

    function fundCollateral(bytes32 mandateId) external {
        Mandate storage mandate = mandates[mandateId];
        require(msg.sender == mandate.worker, "worker only");
        require(mandate.status == Status.Active, "mandate not active");
        require(mandate.requiredCollateral > 0, "collateral not required");
        require(mandate.lockedCollateral == 0, "collateral already funded");
        require(
            settlementToken.transferFrom(
                msg.sender,
                address(this),
                mandate.requiredCollateral
            ),
            "collateral funding failed"
        );
        mandate.lockedCollateral = mandate.requiredCollateral;
        emit CollateralFunded(mandateId, mandate.requiredCollateral);
    }

    function submitDeliverable(bytes32 mandateId, bytes32 deliverableHash) external {
        Mandate storage mandate = mandates[mandateId];
        require(msg.sender == mandate.worker, "worker only");
        require(mandate.status == Status.Active, "mandate not active");
        require(
            mandate.requiredCollateral == 0 ||
                mandate.lockedCollateral == mandate.requiredCollateral,
            "collateral required"
        );
        mandate.deliverableHash = deliverableHash;
        mandate.status = Status.Delivered;
        emit DeliverableSubmitted(mandateId, deliverableHash);
    }

    function releasePayment(bytes32 mandateId) external {
        Mandate storage mandate = mandates[mandateId];
        require(
            msg.sender == mandate.buyer || msg.sender == arbiter,
            "buyer or arbiter only"
        );
        require(
            mandate.status == Status.Active || mandate.status == Status.Delivered,
            "mandate not releasable"
        );
        require(
            mandate.requiredCollateral == 0 ||
                mandate.lockedCollateral == mandate.requiredCollateral,
            "collateral required"
        );
        mandate.status = Status.Resolved;
        uint256 workerPayout = mandate.amount + mandate.lockedCollateral;
        require(settlementToken.transfer(mandate.worker, workerPayout), "payout failed");
        emit MandateSettled(mandateId, workerPayout);
    }

    function adjudicate(
        bytes32 mandateId,
        bytes32 caseId,
        uint256 slashPercentage,
        uint256 plaintiffAward,
        uint256 defendantAward,
        string calldata rulingHash
    ) external onlyArbiter {
        Mandate storage mandate = mandates[mandateId];
        require(
            mandate.status == Status.Active || mandate.status == Status.Delivered,
            "mandate not adjudicable"
        );
        require(slashPercentage <= 100, "invalid slash");
        require(
            plaintiffAward + defendantAward == mandate.amount,
            "awards must equal mandate amount"
        );
        uint256 collateralSlash = (
            mandate.lockedCollateral * slashPercentage
        ) / 100;

        mandate.status = Status.Resolved;
        if (plaintiffAward + collateralSlash > 0) {
            require(
                settlementToken.transfer(
                    mandate.buyer,
                    plaintiffAward + collateralSlash
                ),
                "plaintiff transfer failed"
            );
        }
        uint256 workerPayout = (
            defendantAward + mandate.lockedCollateral - collateralSlash
        );
        if (workerPayout > 0) {
            require(
                settlementToken.transfer(mandate.worker, workerPayout),
                "defendant transfer failed"
            );
        }
        emit DisputeResolved(
            mandateId,
            caseId,
            slashPercentage,
            plaintiffAward,
            defendantAward,
            rulingHash
        );
    }
}
